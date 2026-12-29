import unittest
from copy import deepcopy
from data import MOCK_DATA, get_jobs, get_companies, complete_job, summarize_jobs
from routing import plan_dispatch, approve_assignment

class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.regions = deepcopy(MOCK_DATA)
        self.jobs, self.companies = get_jobs(), get_companies()
    def test_preview_does_not_mutate_and_respects_capacity(self):
        before = deepcopy(self.jobs)
        plan = plan_dispatch(self.regions, self.jobs, self.companies)
        self.assertEqual(before, self.jobs)
        self.assertEqual([(a["job_id"],a["company_id"]) for a in plan["assignments"]], [("J01","C01"),("J03","C02")])
        self.assertEqual(plan["unassigned"][0]["job_id"], "J02")
    def test_approve_and_complete_once(self):
        approve_assignment(self.regions,self.jobs,self.companies,"J01","C01")
        with self.assertRaises(ValueError):
            approve_assignment(self.regions,self.jobs,self.companies,"J02","C01")
        complete_job(self.jobs,"J01",12.5)
        with self.assertRaises(ValueError):
            complete_job(self.jobs,"J01",12.5)
        self.assertEqual(summarize_jobs(self.jobs)["collected_kg"],12.5)
        self.assertIn("J02", [a["job_id"] for a in plan_dispatch(self.regions,self.jobs,self.companies)["assignments"]])
    def test_blocked_region_and_inactive_company(self):
        self.regions[0]["accessibility"] = 0
        self.companies[1]["contract_active"] = False
        plan=plan_dispatch(self.regions,self.jobs,self.companies)
        self.assertEqual([a["job_id"] for a in plan["assignments"]],["J02"])
    def test_invalid_completion(self):
        with self.assertRaises(ValueError):
            complete_job(self.jobs,"J01",1)
        approve_assignment(self.regions,self.jobs,self.companies,"J01","C01")
        for amount in (-1,float("nan"),float("inf")):
            with self.assertRaises(ValueError):
                complete_job(self.jobs,"J01",amount)

if __name__ == "__main__":
    unittest.main()
