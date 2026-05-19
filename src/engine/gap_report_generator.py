"""
综合断层报告生成器
汇总三种类型的断层检测结果，按患者ID聚合，生成科室级断层统计
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime

from .gap_detection_rules import GapDetectionRules
from ..data.alignment_engine import PatientTimeline, PatientEvent
from .temporal_chain_builder import PatientChain
from .type_a_detector import TypeADetector, TypeAGap, create_type_a_detector
from .type_b_detector import TypeBDetector, TypeBGap, create_type_b_detector
from .type_c_detector import TypeCDetector, TypeCGap, create_type_c_detector


@dataclass
class GapReport:
    """断层报告"""
    report_id: str
    generated_at: datetime
    total_gaps: int
    type_a_gaps: List[Dict[str, Any]]
    type_b_gaps: List[Dict[str, Any]]
    type_c_gaps: List[Dict[str, Any]]
    patient_summary: List[Dict[str, Any]]
    department_summary: Dict[str, Dict[str, int]]
    high_risk_patients: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            'report_id': self.report_id,
            'generated_at': self.generated_at.isoformat(),
            'total_gaps': self.total_gaps,
            'type_a_count': len(self.type_a_gaps),
            'type_b_count': len(self.type_b_gaps),
            'type_c_count': len(self.type_c_gaps),
            'type_a_gaps': self.type_a_gaps,
            'type_b_gaps': self.type_b_gaps,
            'type_c_gaps': self.type_c_gaps,
            'patient_summary': self.patient_summary,
            'department_summary': self.department_summary,
            'high_risk_patients': self.high_risk_patients
        }


class GapReportGenerator:
    """综合断层报告生成器"""

    def __init__(
        self,
        rules_engine: Optional[GapDetectionRules] = None,
        window_hours: int = 8
    ):
        self.rules_engine = rules_engine or GapDetectionRules()
        self.window_hours = window_hours

        # 创建各类型检测器
        self.type_a_detector = TypeADetector(self.rules_engine)
        self.type_b_detector = TypeBDetector(self.rules_engine)
        self.type_c_detector = TypeCDetector(self.rules_engine)

        self._report_counter = 0

    def _generate_report_id(self) -> str:
        """生成唯一报告ID"""
        self._report_counter += 1
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        return f"REPORT_{timestamp}_{self._report_counter:04d}"

    def detect_all_gaps(
        self, timelines: Dict[str, PatientTimeline]
    ) -> tuple:
        """
        检测所有类型的断层

        Args:
            timelines: 患者时间线字典

        Returns:
            (类型A断层列表, 类型B断层列表, 类型C断层列表)
        """
        type_a_gaps = self.type_a_detector.detect_gaps(timelines)
        type_b_gaps = self.type_b_detector.detect_gaps(timelines)
        type_c_gaps = self.type_c_detector.detect_gaps(timelines)

        return type_a_gaps, type_b_gaps, type_c_gaps

    def generate_patient_summary(
        self,
        type_a_gaps: List[TypeAGap],
        type_b_gaps: List[TypeBGap],
        type_c_gaps: List[TypeCGap],
        timelines: Dict[str, PatientTimeline]
    ) -> List[Dict[str, Any]]:
        """
        生成患者级汇总

        Args:
            type_a_gaps: 类型A断层列表
            type_b_gaps: 类型B断层列表
            type_c_gaps: 类型C断层列表
            timelines: 患者时间线字典

        Returns:
            患者汇总列表
        """
        # 统计每个患者的断层
        patient_gaps: Dict[str, Dict[str, List]] = {}

        for gap in type_a_gaps:
            if gap.patient_id not in patient_gaps:
                patient_gaps[gap.patient_id] = {'type_a': [], 'type_b': [], 'type_c': []}
            patient_gaps[gap.patient_id]['type_a'].append(gap)

        for gap in type_b_gaps:
            if gap.patient_id not in patient_gaps:
                patient_gaps[gap.patient_id] = {'type_a': [], 'type_b': [], 'type_c': []}
            patient_gaps[gap.patient_id]['type_b'].append(gap)

        for gap in type_c_gaps:
            if gap.patient_id not in patient_gaps:
                patient_gaps[gap.patient_id] = {'type_a': [], 'type_b': [], 'type_c': []}
            patient_gaps[gap.patient_id]['type_c'].append(gap)

        # 生成汇总
        summary = []
        for patient_id, gaps in patient_gaps.items():
            timeline = timelines.get(patient_id)
            patient_summary = {
                'patient_id': patient_id,
                'bed_number': timeline.bed_number if timeline else '未知',
                'department': timeline.department if timeline else '未知',
                'total_gaps': len(gaps['type_a']) + len(gaps['type_b']) + len(gaps['type_c']),
                'type_a_count': len(gaps['type_a']),
                'type_b_count': len(gaps['type_b']),
                'type_c_count': len(gaps['type_c']),
                'risk_level': self._calculate_risk_level(
                    len(gaps['type_a']), len(gaps['type_b']), len(gaps['type_c'])
                ),
                'gap_ids': (
                    [g.gap_id for g in gaps['type_a']] +
                    [g.gap_id for g in gaps['type_b']] +
                    [g.gap_id for g in gaps['type_c']]
                )
            }
            summary.append(patient_summary)

        # 按风险级别和断层数排序
        summary.sort(key=lambda x: (
            -self._risk_level_weight(x['risk_level']),
            -x['total_gaps']
        ))

        return summary

    def _calculate_risk_level(
        self, type_a_count: int, type_b_count: int, type_c_count: int
    ) -> str:
        """计算风险等级"""
        total = type_a_count + type_b_count + type_c_count

        # 类型A（护理已报告但医生未处理）权重最高
        critical_score = type_a_count * 3 + type_b_count * 2 + type_c_count

        if critical_score >= 5 or type_a_count >= 2:
            return 'critical'
        elif critical_score >= 2 or type_a_count >= 1:
            return 'attention'
        else:
            return 'normal'

    def _risk_level_weight(self, risk_level: str) -> int:
        """风险等级权重"""
        weights = {'critical': 3, 'attention': 2, 'normal': 1}
        return weights.get(risk_level, 0)

    def generate_department_summary(
        self,
        type_a_gaps: List[TypeAGap],
        type_b_gaps: List[TypeBGap],
        type_c_gaps: List[TypeCGap]
    ) -> Dict[str, Dict[str, int]]:
        """
        生成科室级汇总

        Args:
            type_a_gaps: 类型A断层列表
            type_b_gaps: 类型B断层列表
            type_c_gaps: 类型C断层列表

        Returns:
            科室汇总字典
        """
        dept_summary: Dict[str, Dict[str, int]] = {}

        for gap in type_a_gaps:
            if gap.department not in dept_summary:
                dept_summary[gap.department] = {'type_a': 0, 'type_b': 0, 'type_c': 0}
            dept_summary[gap.department]['type_a'] += 1

        for gap in type_b_gaps:
            if gap.department not in dept_summary:
                dept_summary[gap.department] = {'type_a': 0, 'type_b': 0, 'type_c': 0}
            dept_summary[gap.department]['type_b'] += 1

        for gap in type_c_gaps:
            if gap.department not in dept_summary:
                dept_summary[gap.department] = {'type_a': 0, 'type_b': 0, 'type_c': 0}
            dept_summary[gap.department]['type_c'] += 1

        # 计算总计
        for dept, counts in dept_summary.items():
            counts['total'] = counts['type_a'] + counts['type_b'] + counts['type_c']

        return dept_summary

    def identify_high_risk_patients(
        self, patient_summary: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        识别高风险患者

        Args:
            patient_summary: 患者汇总列表

        Returns:
            高风险患者列表
        """
        high_risk = [
            p for p in patient_summary
            if p['risk_level'] in ('critical', 'attention')
        ]
        return high_risk[:10]  # 最多返回10个

    def generate_report(
        self, timelines: Dict[str, PatientTimeline]
    ) -> GapReport:
        """
        生成完整断层报告

        Args:
            timelines: 患者时间线字典

        Returns:
            GapReport: 断层报告
        """
        # 检测所有断层
        type_a_gaps, type_b_gaps, type_c_gaps = self.detect_all_gaps(timelines)

        # 生成汇总
        patient_summary = self.generate_patient_summary(
            type_a_gaps, type_b_gaps, type_c_gaps, timelines
        )
        department_summary = self.generate_department_summary(
            type_a_gaps, type_b_gaps, type_c_gaps
        )
        high_risk_patients = self.identify_high_risk_patients(patient_summary)

        # 创建报告
        report = GapReport(
            report_id=self._generate_report_id(),
            generated_at=datetime.now(),
            total_gaps=len(type_a_gaps) + len(type_b_gaps) + len(type_c_gaps),
            type_a_gaps=self.type_a_detector.export_gaps_to_dict(type_a_gaps),
            type_b_gaps=self.type_b_detector.export_gaps_to_dict(type_b_gaps),
            type_c_gaps=self.type_c_detector.export_gaps_to_dict(type_c_gaps),
            patient_summary=patient_summary,
            department_summary=department_summary,
            high_risk_patients=high_risk_patients
        )

        return report

    def print_report_summary(self, report: GapReport):
        """打印报告摘要（用于CLI）"""
        print("\n" + "=" * 60)
        print(f"断层检测报告 - {report.report_id}")
        print(f"生成时间: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)

        print(f"\n【总体统计】")
        print(f"  总断层数: {report.total_gaps}")
        print(f"  类型A（护理记录但医生未处理）: {len(report.type_a_gaps)}")
        print(f"  类型B（医生处理但护理未记录）: {len(report.type_b_gaps)}")
        print(f"  类型C（时间矛盾）: {len(report.type_c_gaps)}")

        print(f"\n【科室分布】")
        for dept, counts in report.department_summary.items():
            print(f"  {dept}: 共{counts['total']}个断层 "
                  f"(A:{counts['type_a']}, B:{counts['type_b']}, C:{counts['type_c']})")

        print(f"\n【高风险患者】(共{len(report.high_risk_patients)}人)")
        for patient in report.high_risk_patients[:5]:
            print(f"  [{patient['risk_level']}] {patient['patient_id']} "
                  f"(床号:{patient['bed_number']}, 科室:{patient['department']}) "
                  f"- {patient['total_gaps']}个断层")

        print("\n" + "=" * 60)


def create_report_generator(
    rules_engine: Optional[GapDetectionRules] = None,
    window_hours: int = 8
) -> GapReportGenerator:
    """创建报告生成器（便捷函数）"""
    return GapReportGenerator(rules_engine=rules_engine, window_hours=window_hours)


if __name__ == "__main__":
    # 测试
    from ..data.alignment_engine import AlignmentEngine
    from ..data.nursing_handoff_adapter import generate_sample_nursing_data
    from ..data.doctor_progress_adapter import generate_sample_doctor_data

    # 生成测试数据
    nursing_records = generate_sample_nursing_data()
    doctor_records = generate_sample_doctor_data()

    # 对齐数据
    alignment_engine = AlignmentEngine(window_hours=8)
    timelines = alignment_engine.align_by_patient_id(nursing_records, doctor_records)

    # 生成报告
    generator = create_report_generator()
    report = generator.generate_report(timelines)

    # 打印摘要
    generator.print_report_summary(report)

    # 打印JSON格式完整报告
    import json
    print("\n【完整报告JSON】")
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))