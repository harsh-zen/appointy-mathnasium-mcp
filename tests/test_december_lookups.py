import base64
import json
import unittest
from unittest.mock import AsyncMock, patch

from appointy_mathnasium_mcp import clients, scopes, support_reads

G = "grp_test"
C = G + "/com_test"
L = C + "/loc_test"
S = C + "/stu_test"
U = C + "/cust_test"
E = S + "/enr_test"


def encoded(value):
    return {"data": {"mathnasiumSearchEntity": {
        "encodedData": base64.b64encode(json.dumps(value).encode()).decode()
    }}}


class DecemberLookupTests(unittest.IsolatedAsyncioTestCase):
    async def test_null_full_name_fallback_filters_before_hydration(self):
        client = clients.AppointyClient()
        rows = [
            {"appointy_id": C + "/stu_other", "first_name": "Vihaan", "last_name": "Other"},
            {"appointy_id": S, "first_name": "Vihaan", "last_name": "Rane"},
        ]
        with (
            patch.object(clients, "MATHNASIUM_GROUP_ID", G),
            patch.object(client, "_graphql", AsyncMock(side_effect=[encoded(None), encoded(rows)])),
            patch.object(client, "get_student_detail_graphql", AsyncMock(return_value={"data": {"student": {"id": S}}})) as detail,
        ):
            result = await client.find_students_graphql(parent_id=G, student_name="Vihaan Rane", limit=1)
            detail.assert_awaited_once_with(company_id=C, student_id=S)
            self.assertEqual(result["data"]["students"]["edges"][0]["node"]["id"], S)

    async def test_scoped_search_uses_native_paging(self):
        client = clients.AppointyClient()
        with patch.object(client, "_graphql", AsyncMock(return_value={})) as gql:
            await client.find_students_graphql(parent_id=L, location_id=L, company_scope_id=C,
                                               student_name="Vihaan Rane", after="next", limit=2)
            args = gql.call_args.kwargs
            self.assertEqual(args["variables"], {"parent": L, "first": 2, "query": "Vihaan Rane", "after": "next"})
            self.assertIn("pageInfo", args["query"])

    async def test_surname_sent_upstream(self):
        client = clients.AppointyClient()
        with patch.object(client, "_graphql", AsyncMock(return_value={})) as gql:
            await client.find_guardians_graphql(parent_id=C, company_scope_id=C, last_name="Goodwin")
            self.assertEqual(gql.call_args.kwargs["variables"]["lastName"], "Goodwin")
            self.assertIn("lastName: $lastName", gql.call_args.kwargs["query"])

    async def test_student_only_balance_and_slots(self):
        student = {"id": S, "primaryGuardianId": U, "enrolments": [
            {"id": E, "startDate": "2026-12-01T00:00:00Z", "terminationDate": "2026-12-31T00:00:00Z"},
        ]}
        args = dict(entity_type="bookable_slots", student_id=S, parent_id=L, service_id="srv_1",
                    start="2026-12-21T00:00:00Z", end="2026-12-24T00:00:00Z", duration=3600)
        with (
            patch.object(scopes, "MATHNASIUM_GROUP_ID", G),
            patch.object(support_reads, "_student_booking_context", AsyncMock(return_value=student)),
            patch.object(support_reads, "graphql", AsyncMock(return_value={})) as gql,
        ):
            await support_reads.read_entity(entity_type="enrollment_balance", student_id=S)
            self.assertEqual(gql.call_args.args[1]["g"], U)
            await support_reads.read_entity(**args)
            self.assertEqual(gql.call_args.args[1]["f"][0]["enrolmentId"], E)
            student["enrolments"].append({**student["enrolments"][0], "id": S + "/enr_second"})
            with self.assertRaisesRegex(ValueError, "No unique enrollment"):
                await support_reads.read_entity(**args)
            with self.assertRaisesRegex(ValueError, "belong"):
                await support_reads.read_entity(**args, enrollment_id=C + "/stu_different/enr_1")

    async def test_availability_preserves_override_and_separate_block(self):
        override = {"builtSlot": {"capacity": 4, "slot": {"startTime": "09:00"}}}
        payload = {"listOpenHourRulesForAvailability": {"openHours": [
            {"id": "rule", "openHour": [{"exceptions": [override]}]},
        ]}, "listBlockHourRulesForCalendar": {"blockHours": [{"id": "block"}]}}
        with (
            patch.object(scopes, "MATHNASIUM_GROUP_ID", G),
            patch.object(support_reads, "graphql", AsyncMock(return_value=payload)),
        ):
            result = await support_reads.read_entity(entity_type="availability_window", parent_id=L,
                start="2026-12-21T00:00:00Z", end="2026-12-24T00:00:00Z")
        self.assertEqual(result["data"]["listOpenHourRulesForAvailability"]["items"][0]["openHour"][0]["exceptions"], [override])
        self.assertEqual(result["data"]["listBlockHourRulesForCalendar"]["items"], [{"id": "block"}])

    async def test_guardian_restriction_and_defaults_use_separate_reads(self):
        with (
            patch.object(scopes, "MATHNASIUM_GROUP_ID", G),
            patch.object(support_reads, "graphql", AsyncMock(return_value={})) as gql,
        ):
            await support_reads.read_entity(
                entity_type="guardian_booking_restrictions", company=C, guardian_id=U
            )
            self.assertEqual(gql.call_args.args[1], {"p": C, "id": U})
            self.assertIn("consumerRestriction(", gql.call_args.args[0])
            await support_reads.read_entity(entity_type="guardian_booking_defaults", company=C)
            self.assertEqual(gql.call_args.args[1], {"p": C})
            self.assertIn("customerSetting(", gql.call_args.args[0])

    async def test_location_guardians_keeps_location_and_cursor(self):
        payload = {"customers": {
            "edges": [{"node": {"id": U}}, {"node": {"id": "grp_other/com_1/cust_2"}}],
            "pageInfo": {"hasNextPage": True, "endCursor": "next"},
        }}
        with (
            patch.object(scopes, "MATHNASIUM_GROUP_ID", G),
            patch.object(support_reads, "graphql", AsyncMock(return_value=payload)) as gql,
        ):
            args = dict(entity_type="location_guardians", parent_id=L, limit=2)
            first = await support_reads.read_entity(**args)
            self.assertEqual(first["data"]["items"], [{"id": U}])
            self.assertIn("direction:Descending", gql.call_args.args[0])
            self.assertEqual(gql.call_args.args[1]["l"], [L])
            payload["customers"]["pageInfo"] = {"hasNextPage": False}
            await support_reads.read_entity(**args, cursor=first["next_cursor"])
            self.assertEqual(gql.call_args.args[1]["a"], "next")
