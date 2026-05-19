"""
类型B断层检测器
检测医生处理了但护理未记录的断层
当医生查房记录了某项处理措施，但护理交班记录中无对应执行记录
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any

from .gap_detection_rules import GapDetectionRules, GapType, DOCTOR_TO_NURSING_ACTIONS
from ..data.alignment_engine import PatientTimeline, PatientEvent


@dataclass
class TypeBGap:
    """类型B断层"""
    patient_id: str
    bed_number: str
    department: str
    gap_id: str
    doctor_action: PatientEvent
    severity: str
    matched_rule_id: Optional[str] = None
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            'gap_id': self.gap_id,
            'gap_type': 'type_b',
            'patient_id': self.patient_id,
            'bed_number': self.bed_number,
            'department': self.department,
            'gap_time': self.doctor_action.event_time.isoformat(),
            'severity': self.severity,
            'doctor_action_type': self.doctor_action.event_type,
            'doctor_action_description': self.doctor_action.description,
            'doctor_action_time': self.doctor_action.event_time.isoformat(),
            'matched_rule_id': self.matched_rule_id,
            'description': self.description
        }

    def __post_init__(self):
        # 如果gap_time还未设置，使用doctor_action的时间
        if not hasattr(self, '_gap_time') or self._gap_time is None:
            self._gap_time = self.doctor_action.event_time


class TypeBDetector:
    """类型B断层检测器"""

    def __init__(self, rules_engine: Optional[GapDetectionRules] = None):
        self.rules_engine = rules_engine or GapDetectionRules()
        self.gaps: List[TypeBGap] = []
        self._gap_counter = 0

    def _generate_gap_id(self) -> str:
        """生成唯一断层ID"""
        self._gap_counter += 1
        return f"GAP_B_{self._gap_counter:04d}"

    def extract_doctor_actions_requiring_nursing(
        self, timeline: PatientTimeline
    ) -> List[PatientEvent]:
        """
        抽取需要护理执行的医生处理措施

        Args:
            timeline: 患者时间线

        Returns:
            需要护理执行的医生处理事件列表
        """
        action_events = []

        for event in timeline.events:
            if event.event_category != 'doctor':
                continue

            # 检查该医生处理是否需要护理执行
            expected_nursing_types = DOCTOR_TO_NURSING_ACTIONS.get(
                event.event_type, []
            )

            if expected_nursing_types:
                action_events.append(event)

        return action_events

    def find_nursing_events_in_window(
        self,
        timeline: PatientTimeline,
        doctor_action: PatientEvent,
        window_hours: int = 8
    ) -> List[PatientEvent]:
        """
        在时间窗口内查找护理记录

        Args:
            timeline: 患者时间线
            doctor_action: 医生处理事件
            window_hours: 时间窗口（小时）

        Returns:
            时间窗口内的护理事件列表
        """
        window_start = doctor_action.event_time - timedelta(hours=2)  # 医嘱可能提前开
        window_end = doctor_action.event_time + timedelta(hours=window_hours)

        nursing_events = []
        for event in timeline.events:
            if event.event_category != 'nursing':
                continue

            if window_start <= event.event_time <= window_end:
                nursing_events.append(event)

        return nursing_events

    def match_doctor_to_nursing(
        self,
        doctor_action: PatientEvent,
        nursing_events: List[PatientEvent]
    ) -> bool:
        """
        判断医生处理是否被护理执行记录

        Args:
            doctor_action: 医生处理事件
            nursing_events: 护理事件列表

        Returns:
            True表示有记录，False表示未记录（断层）
        """
        if not nursing_events:
            return False

        # 获取该医生处理类型对应的护理执行类型
        expected_nursing_types = DOCTOR_TO_NURSING_ACTIONS.get(
            doctor_action.event_type, []
        )

        if not expected_nursing_types:
            return True

        # 检查护理是否有对应的执行记录
        for nursing_event in nursing_events:
            if nursing_event.event_type in expected_nursing_types:
                return True

        return False

    def detect_gaps_in_timeline(
        self, timeline: PatientTimeline
    ) -> List[TypeBGap]:
        """
        检测单个患者时间线中的类型B断层

        Args:
            timeline: 患者时间线

        Returns:
            类型B断层列表
        """
        gaps = []

        # 1. 抽取需要护理执行的医生处理
        doctor_actions = self.extract_doctor_actions_requiring_nursing(timeline)

        for doctor_action in doctor_actions:
            # 2. 在时间窗口内查找护理记录
            nursing_events = self.find_nursing_events_in_window(
                timeline, doctor_action,
                window_hours=self.rules_engine.config.window_hours
            )

            # 3. 判断是否匹配到护理记录
            is_recorded = self.match_doctor_to_nursing(doctor_action, nursing_events)

            if is_recorded:
                continue

            # 4. 检测到断层
            matched_rule = self.rules_engine.match_rule(
                nursing_event_type='',
                doctor_event_types=[doctor_action.event_type],
                gap_type=GapType.TYPE_B_DOCTOR_ACTION_NURSING_MISSED
            )

            description = (
                f"医生记录了{doctor_action.event_type}「{doctor_action.description}」，"
                f"但护理交班记录中无对应执行"
            )

            gap = TypeBGap(
                gap_id=self._generate_gap_id(),
                patient_id=doctor_action.patient_id,
                bed_number=doctor_action.bed_number,
                department=timeline.department,
                doctor_action=doctor_action,
                severity='attention',
                matched_rule_id=matched_rule.rule_id if matched_rule else None,
                description=description
            )
            gaps.append(gap)

        return gaps

    def detect_gaps(
        self, timelines: Dict[str, PatientTimeline]
    ) -> List[TypeBGap]:
        """
        检测所有患者时间线中的类型B断层

        Args:
            timelines: 患者时间线字典

        Returns:
            所有类型B断层列表
        """
        self.gaps = []

        for patient_id, timeline in timelines.items():
            patient_gaps = self.detect_gaps_in_timeline(timeline)
            self.gaps.extend(patient_gaps)

        return self.gaps

    def get_gaps_by_patient(
        self, gaps: List[TypeBGap]
    ) -> Dict[str, List[TypeBGap]]:
        """按患者ID分组断层"""
        by_patient: Dict[str, List[TypeBGap]] = {}
        for gap in gaps:
            if gap.patient_id not in by_patient:
                by_patient[gap.patient_id] = []
            by_patient[gap.patient_id].append(gap)
        return by_patient

    def get_gaps_by_department(
        self, gaps: List[TypeBGap]
    ) -> Dict[str, List[TypeBGap]]:
        """按科室分组断层"""
        by_dept: Dict[str, List[TypeBGap]] = {}
        for gap in gaps:
            if gap.department not in by_dept:
                by_dept[gap.department] = []
            by_dept[gap.department].append(gap)
        return by_dept

    def export_gaps_to_dict(self, gaps: List[TypeBGap]) -> List[Dict[str, Any]]:
        """导出断层列表为可序列化格式"""
        return [gap.to_dict() for gap in gaps]

    def get_summary(self, gaps: List[TypeBGap]) -> Dict[str, Any]:
        """获取断层统计摘要"""
        by_patient = self.get_gaps_by_patient(gaps)
        by_dept = self.get_gaps_by_department(gaps)

        return {
            'total_gaps': len(gaps),
            'affected_patients': len(by_patient),
            'affected_departments': len(by_dept),
            'by_department': {
                dept: len(gaps_list) for dept, gaps_list in by_dept.items()
            }
        }


def create_type_b_detector() -> TypeBDetector:
    """创建类型B检测器（便捷函数）"""
    rules_engine = GapDetectionRules()
    return TypeBDetector(rules_engine=rules_engine)


if __name__ == "__main__":
    # 测试
    from alignment_engine import AlignmentEngine
    from nursing_handoff_adapter import generate_sample_nursing_data
    from doctor_progress_adapter import generate_sample_doctor_data

    # 生成测试数据
    nursing_records = generate_sample_nursing_data()
    doctor_records = generate_sample_doctor_data()

    # 对齐数据
    alignment_engine = AlignmentEngine(window_hours=8)
    timelines = alignment_engine.align_by_patient_id(nursing_records, doctor_records)

    # 检测类型B断层
    detector = create_type_b_detector()
    gaps = detector.detect_gaps(timelines)

    print(f"检测到 {len(gaps)} 个类型B断层\n")

    # 统计摘要
    summary = detector.get_summary(gaps)
    print(f"=== 类型B断层统计 ===")
    print(f"总断层数: {summary['total_gaps']}")
    print(f"涉及患者数: {summary['affected_patients']}")
    print(f"涉及科室数: {summary['affected_departments']}")
    print(f"科室分布: {summary['by_department']}")

    # 打印每个断层详情
    print(f"\n=== 类型B断层详情 ===")
    for gap in gaps:
        print(f"\n[{gap.gap_id}] {gap.patient_id} (床号: {gap.bed_number})")
        print(f"  科室: {gap.department}")
        print(f"  时间: {gap.gap_time}")
        print(f"  医生操作: {gap.doctor_action.event_type}")
        print(f"  操作描述: {gap.doctor_action.description}")
        print(f"  描述: {gap.description}")
        if gap.matched_rule_id:
            print(f"  匹配规则: {gap.matched_rule_id}")