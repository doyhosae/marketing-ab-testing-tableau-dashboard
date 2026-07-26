from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
TABLEAU_DIR = ROOT / "tableau"
TWB = TABLEAU_DIR / "Marketing_AB_Testing_Dashboard.twb"
TWBX = TABLEAU_DIR / "Marketing_AB_Testing_Dashboard.twbx"


class TableauWorkbookTest(unittest.TestCase):
    def test_twb_structure(self) -> None:
        root = ElementTree.parse(TWB).getroot()
        self.assertEqual(root.tag, "workbook")
        self.assertEqual(len(root.find("datasources")), 3)
        self.assertEqual(len(root.find("worksheets")), 6)
        self.assertEqual(len(root.find("dashboards")), 1)

    def test_dashboard_contains_all_worksheets(self) -> None:
        root = ElementTree.parse(TWB).getroot()
        dashboard = root.find("dashboards/dashboard")
        zones = dashboard.findall(".//zone")
        sheet_names = {zone.get("name") for zone in zones if zone.get("name")}
        self.assertEqual(
            sheet_names,
            {
                "01_Experiment_KPIs",
                "02_Overall_Effect_CI",
                "03_Lift_By_Day",
                "04_Lift_By_Hour_Band",
                "05_Lift_By_Exposure",
                "06_Day_Hour_Heatmap",
            },
        )

    def test_dashboard_discloses_source_and_interpretation_limits(self) -> None:
        root = ElementTree.parse(TWB).getroot()
        dashboard_text = "".join(root.find("dashboards/dashboard").itertext())
        self.assertIn("Marketing A/B Testing", dashboard_text)
        self.assertIn("Favio Vázquez", dashboard_text)
        self.assertIn("CC0", dashboard_text)
        self.assertIn("PSA 그룹도 공익광고를 본 그룹입니다", dashboard_text)
        self.assertIn("회사명·실험 기간·광고비", dashboard_text)
        self.assertIn("참고용으로만 봐주세요", dashboard_text)

    def test_packaged_workbook_contains_sources(self) -> None:
        with zipfile.ZipFile(TWBX) as archive:
            names = set(archive.namelist())
        self.assertEqual(
            names,
            {
                "Marketing_AB_Testing_Dashboard.twb",
                "Data/experiment_overall.csv",
                "Data/segment_effects.csv",
                "Data/day_hour_effects.csv",
                "Data/Extracts/experiment_overall.hyper",
                "Data/Extracts/segment_effects.hyper",
                "Data/Extracts/day_hour_effects.hyper",
            },
        )


if __name__ == "__main__":
    unittest.main()
