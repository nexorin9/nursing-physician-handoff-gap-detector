"""
类型A断层检测器
检测护理记录了但医生未处理的断层
当护理交班记录了某项护理事项并标注"已报告医生"，但后续查房记录中无对应处理记录
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any, Set

from .gap_detection_rules import GapDetectionRules, GapType, GapRule, NURSING_TO_DOCTOR_EVENTS
from ..data.alignment_engine import PatientTimeline, PatientEvent
from .temporal_chain_builder import PatientChain, TimelineEvent


@dataclass
class TypeAGap:
    """类型A断层"""
    patient_id: str
    bed_number: str
    department: str
    gap_id: str
    nursing_event: PatientEvent
    doctor_response: Optional[str]  # 护理记录中标注的医生回应（如果有）
    gap_time: datetime
    severity: str
    matched_rule_id: Optional[str]
    description: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            'gap_id': self.gap_id,
            'gap_type': 'type_a',
            'patient_id': self.patient_id,
            'bed_number': self.bed_number,
            'department': self.department,
            'gap_time': self.gap_time.isoformat(),
            'severity': self.severity,
            'nursing_event_type': self.nursing_event.event_type,
            'nursing_event_description': self.nursing_event.description,
            'nursing_event_time': self.nursing_event.event_time.isoformat(),
            'reported_to_doctor': self.nursing_event.reported_to_doctor,
            'doctor_response_recorded': self.doctor_response,
            'matched_rule_id': self.matched_rule_id,
            'description': self.description
        }


class TypeADetector:
    """类型A断层检测器"""

    def __init__(self, rules_engine: Optional[GapDetectionRules] = None):
        self.rules_engine = rules_engine or GapDetectionRules()
        self.gaps: List[TypeAGap] = []
        self._gap_counter = 0

    def _generate_gap_id(self) -> str:
        """生成唯一断层ID"""
        self._gap_counter += 1
        return f"GAP_A_{self._gap_counter:04d}"

    def extract_nursing_critical_events(
        self, timeline: PatientTimeline
    ) -> List[PatientEvent]:
        """
        抽取护理事件中的关键事件（需要医生处理的事件）

        Args:
            timeline: 患者时间线

        Returns:
            需要关注的关键护理事件列表
        """
        critical_events = []

        for event in timeline.events:
            if event.event_category != 'nursing':
                continue

            # 规则引擎判断该事件是否需要医生处理
            doctor_event_types = NURSING_TO_DOCTOR_EVENTS.get(
                event.event_type, []
            )

            if doctor_event_types:
                # 该护理事件需要医生处理
                critical_events.append(event)

        return critical_events

    def find_doctor_actions_in_window(
        self,
        timeline: PatientTimeline,
        nursing_event: PatientEvent,
        window_hours: int = 8
    ) -> List[PatientEvent]:
        """
        在时间窗口内查找医生处理记录

        Args:
            timeline: 患者时间线
            nursing_event: 护理事件
            window_hours: 时间窗口（小时）

        Returns:
            时间窗口内的医生处理事件列表
        """
        window_start = nursing_event.event_time
        window_end = nursing_event.event_time + timedelta(hours=window_hours)

        doctor_actions = []
        for event in timeline.events:
            if event.event_category != 'doctor':
                continue

            # 检查是否在时间窗口内
            if window_start <= event.event_time <= window_end:
                doctor_actions.append(event)

        return doctor_actions

    def match_nursing_to_doctor(
        self,
        nursing_event: PatientEvent,
        doctor_actions: List[PatientEvent]
    ) -> bool:
        """
        判断护理事件是否已被医生处理

        Args:
            nursing_event: 护理事件
            doctor_actions: 医生处理事件列表

        Returns:
            True表示已处理，False表示未处理（断层）
        """
        if not doctor_actions:
            return False

        # 获取该护理事件类型对应的医生应处理事件类型
        expected_doctor_types = NURSING_TO_DOCTOR_EVENTS.get(
            nursing_event.event_type, []
        )

        if not expected_doctor_types:
            # 没有预期的医生处理类型，可能不需要处理
            return True

        # 检查医生是否有对应的处理
        for action in doctor_actions:
            if action.event_type in expected_doctor_types:
                return True

        return False

    def detect_gaps_in_timeline(
        self, timeline: PatientTimeline
    ) -> List[TypeAGap]:
        """
        检测单个患者时间线中的类型A断层

        Args:
            timeline: 患者时间线

        Returns:
            类型A断层列表
        """
        gaps = []

        # 1. 抽取护理关键事件
        nursing_events = self.extract_nursing_critical_events(timeline)

        for nursing_event in nursing_events:
            # 2. 在时间窗口内查找医生处理
            doctor_actions = self.find_doctor_actions_in_window(
                timeline, nursing_event,
                window_hours=self.rules_engine.config.window_hours
            )

            # 3. 判断是否匹配到处理
            is_handled = self.match_nursing_to_doctor(nursing_event, doctor_actions)

            if is_handled:
                continue

            # 4. 检测到断层
            # 尝试匹配规则
            matched_rule = self.rules_engine.match_rule(
                nursing_event_type=nursing_event.event_type,
                doctor_event_types=[a.event_type for a in doctor_actions],
                gap_type=GapType.TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED,
                reported_to_doctor=nursing_event.reported_to_doctor,
                severity=nursing_event.severity
            )

            # 获取医生回应（如果有）
            doctor_response = nursing_event.doctor_response

            # 如果护理记录标注了"已报告医生"但医生无回应，这是强断层信号
            if nursing_event.reported_to_doctor and not doctor_response:
                severity = nursing_event.severity
                description = (
                    f"护理记录患者{nursing_event.event_type}，"
                    f"已报告医生但{nursing_event.event_time.strftime('%H:%M')}后的查房记录中"
                    f"无对应处理"
                )
            elif nursing_event.severity == 'critical':
                description = (
                    f"患者发生{nursing_event.event_type}（严重），"
                    f"但查房记录中无对应处理"
                )
            else:
                description = (
                    f"护理记录了{nursing_event.event_type}，"
                    f"但医生查房记录中无对应处理"
                )

            gap = TypeAGap(
                gap_id=self._generate_gap_id(),
                patient_id=nursing_event.patient_id,
                bed_number=nursing_event.bed_number,
                department=timeline.department,
                nursing_event=nursing_event,
                doctor_response=doctor_response,
                gap_time=nursing_event.event_time,
                severity=nursing_event.severity,
                matched_rule_id=matched_rule.rule_id if matched_rule else None,
                description=description
            )
            gaps.append(gap)

        return gaps

    def detect_gaps(
        self, timelines: Dict[str, PatientTimeline]
    ) -> List[TypeAGap]:
        """
        检测所有患者时间线中的类型A断层

        Args:
            timelines: 患者时间线字典

        Returns:
            所有类型A断层列表
        """
        self.gaps = []

        for patient_id, timeline in timelines.items():
            patient_gaps = self.detect_gaps_in_timeline(timeline)
            self.gaps.extend(patient_gaps)

        return self.gaps

    def get_gaps_by_patient(
        self, gaps: List[TypeAGap]
    ) -> Dict[str, List[TypeAGap]]:
        """
        按患者ID分组断层

        Args:
            gaps: 断层列表

        Returns:
            以患者ID为键的断层字典
        """
        by_patient: Dict[str, List[TypeAGap]] = {}
        for gap in gaps:
            if gap.patient_id not in by_patient:
                by_patient[gap.patient_id] = []
            by_patient[gap.patient_id].append(gap)
        return by_patient

    def get_gaps_by_department(
        self, gaps: List[TypeAGap]
    ) -> Dict[str, List[TypeAGap]]:
        """
        按科室分组断层

        Args:
            gaps: 断层列表

        Returns:
            以科室为键的断层字典
        """
        by_dept: Dict[str, List[TypeAGap]] = {}
        for gap in gaps:
            if gap.department not in by_dept:
                by_dept[gap.department] = []
            by_dept[gap.department].append(gap)
        return by_dept

    def export_gaps_to_dict(self, gaps: List[TypeAGap]) -> List[Dict[str, Any]]:
        """
        导出断层列表为可序列化格式

        Args:
            gaps: 断层列表

        Returns:
            可序列化的断层字典列表
        """
        return [gap.to_dict() for gap in gaps]

    def get_summary(self, gaps: List[TypeAGap]) -> Dict[str, Any]:
        """
        获取断层统计摘要

        Args:
            gaps: 断层列表

        Returns:
            统计摘要字典
        """
        by_patient = self.get_gaps_by_patient(gaps)
        by_dept = self.get_gaps_by_department(gaps)

        severity_count = {'critical': 0, 'attention': 0, 'normal': 0}
        for gap in gaps:
            if gap.severity in severity_count:
                severity_count[gap.severity] += 1

        return {
            'total_gaps': len(gaps),
            'affected_patients': len(by_patient),
            'affected_departments': len(by_dept),
            'severity_distribution': severity_count,
            'by_department': {
                dept: len(gaps) for dept, gaps in by_dept.items()
            }
        }


def create_type_a_detector() -> TypeADetector:
    """创建类型A检测器（便捷函数）"""
    rules_engine = GapDetectionRules()
    return TypeADetector(rules_engine=rules_engine)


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

    # 检测类型A断层
    detector = create_type_a_detector()
    gaps = detector.detect_gaps(timelines)

    print(f"检测到 {len(gaps)} 个类型A断层\n")

    # 统计摘要
    summary = detector.get_summary(gaps)
    print(f"=== 类型A断层统计 ===")
    print(f"总断层数: {summary['total_gaps']}")
    print(f"涉及患者数: {summary['affected_patients']}")
    print(f"涉及科室数: {summary['affected_departments']}")
    print(f"严重程度分布: {summary['severity_distribution']}")
    print(f"科室分布: {summary['by_department']}")

    # 打印每个断层详情
    print(f"\n=== 类型A断层详情 ===")
    for gap in gaps:
        print(f"\n[{gap.gap_id}] {gap.patient_id} (床号: {gap.bed_number})")
        print(f"  科室: {gap.department}")
        print(f"  时间: {gap.gap_time}")
        print(f"  严重程度: {gap.severity}")
        print(f"  护理事件: {gap.nursing_event.event_type}")
        print(f"  描述: {gap.description}")
        if gap.matched_rule_id:
            print(f"  匹配规则: {gap.matched_rule_id}")