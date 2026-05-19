"""
类型C断层检测器
检测时间矛盾的断层
当双方都有记录，但时间上存在矛盾（如护理记录"20:00发热"但医生记录"19:30已处理"）
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any

from .gap_detection_rules import GapDetectionRules, GapType, NURSING_TO_DOCTOR_EVENTS
from ..data.alignment_engine import PatientTimeline, PatientEvent


@dataclass
class TypeCGap:
    """类型C断层（时间矛盾）"""
    patient_id: str
    bed_number: str
    department: str
    gap_id: str
    nursing_event: PatientEvent
    doctor_action: PatientEvent
    gap_time: datetime
    contradiction_type: str  # 'nursing_after_doctor' or 'excessive_lag'
    time_diff_hours: float
    severity: str
    matched_rule_id: Optional[str]
    description: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            'gap_id': self.gap_id,
            'gap_type': 'type_c',
            'patient_id': self.patient_id,
            'bed_number': self.bed_number,
            'department': self.department,
            'gap_time': self.gap_time.isoformat(),
            'contradiction_type': self.contradiction_type,
            'time_diff_hours': round(self.time_diff_hours, 2),
            'severity': self.severity,
            'nursing_event': {
                'event_type': self.nursing_event.event_type,
                'description': self.nursing_event.description,
                'event_time': self.nursing_event.event_time.isoformat()
            },
            'doctor_action': {
                'event_type': self.doctor_action.event_type,
                'description': self.doctor_action.description,
                'action_time': self.doctor_action.event_time.isoformat()
            },
            'matched_rule_id': self.matched_rule_id,
            'description': self.description
        }


class TypeCDetector:
    """类型C断层检测器（时间矛盾）"""

    def __init__(self, rules_engine: Optional[GapDetectionRules] = None):
        self.rules_engine = rules_engine or GapDetectionRules()
        self.gaps: List[TypeCGap] = []
        self._gap_counter = 0

    def _generate_gap_id(self) -> str:
        """生成唯一断层ID"""
        self._gap_counter += 1
        return f"GAP_C_{self._gap_counter:04d}"

    def find_matching_pairs(
        self, timeline: PatientTimeline
    ) -> List[tuple]:
        """
        查找护理事件和医生处理事件的匹配对

        Args:
            timeline: 患者时间线

        Returns:
            (护理事件, 医生事件) 元组列表
        """
        pairs = []

        nursing_events = [
            e for e in timeline.events
            if e.event_category == 'nursing'
        ]
        doctor_actions = [
            e for e in timeline.events
            if e.event_category == 'doctor'
        ]

        # 查找可匹配的事件对
        for nursing in nursing_events:
            expected_doctor_types = NURSING_TO_DOCTOR_EVENTS.get(
                nursing.event_type, []
            )

            if not expected_doctor_types:
                continue

            for doctor in doctor_actions:
                if doctor.event_type in expected_doctor_types:
                    pairs.append((nursing, doctor))

        return pairs

    def check_time_contradiction(
        self,
        nursing_event: PatientEvent,
        doctor_action: PatientEvent
    ) -> Optional[Dict[str, Any]]:
        """
        检查时间矛盾

        Args:
            nursing_event: 护理事件
            doctor_action: 医生处理事件

        Returns:
            如果存在矛盾返回矛盾信息字典，否则返回None
        """
        # 类型1：护理记录时间 > 医生处理时间（逻辑倒置）
        # 即：护士说"20:00发热已报告医生"，但医生记录"19:30已处理"
        if nursing_event.event_time < doctor_action.event_time:
            # 护理记录时间早于医生处理时间 - 这是正常的
            return None

        # 护理记录时间晚于医生处理时间 - 可能存在时间矛盾
        time_diff = (nursing_event.event_time - doctor_action.event_time).total_seconds() / 3600

        if time_diff > 0.5:  # 超过30分钟的倒置可能是问题
            return {
                'contradiction_type': 'nursing_after_doctor',
                'time_diff_hours': time_diff,
                'gap_time': nursing_event.event_time
            }

        # 类型2：护理滞后记录（护理执行时间晚于医生开医嘱超过合理范围）
        # 如果护理记录时间比医生开医嘱时间晚4小时以上，可能是滞后记录
        if doctor_action.event_type == '开医嘱':
            expected_lag_hours = self.rules_engine.config.rules[0].time_window_hours if self.rules_engine.config.rules else 4

            if time_diff > expected_lag_hours:
                return {
                    'contradiction_type': 'excessive_lag',
                    'time_diff_hours': time_diff,
                    'gap_time': nursing_event.event_time
                }

        return None

    def detect_gaps_in_timeline(
        self, timeline: PatientTimeline
    ) -> List[TypeCGap]:
        """
        检测单个患者时间线中的类型C断层

        Args:
            timeline: 患者时间线

        Returns:
            类型C断层列表
        """
        gaps = []

        # 查找所有匹配的事件对
        pairs = self.find_matching_pairs(timeline)

        for nursing_event, doctor_action in pairs:
            # 检查时间矛盾
            contradiction = self.check_time_contradiction(
                nursing_event, doctor_action
            )

            if not contradiction:
                continue

            # 检测到时间矛盾
            matched_rule = self.rules_engine.match_rule(
                nursing_event_type=nursing_event.event_type,
                doctor_event_types=[doctor_action.event_type],
                gap_type=GapType.TYPE_C_TIME_CONTRADICTION
            )

            contradiction_type = contradiction['contradiction_type']
            time_diff = contradiction['time_diff_hours']

            if contradiction_type == 'nursing_after_doctor':
                description = (
                    f"护理记录{nursing_event.event_type}的时间"
                    f"（{nursing_event.event_time.strftime('%H:%M')}）"
                    f"晚于医生{doctor_action.event_type}时间"
                    f"（{doctor_action.event_time.strftime('%H:%M')}）"
                    f"，相差{time_diff:.1f}小时，存在时间逻辑矛盾"
                )
            else:
                description = (
                    f"护理执行记录时间比医生开医嘱时间滞后"
                    f"{time_diff:.1f}小时，可能存在滞后记录"
                )

            gap = TypeCGap(
                gap_id=self._generate_gap_id(),
                patient_id=nursing_event.patient_id,
                bed_number=nursing_event.bed_number,
                department=timeline.department,
                nursing_event=nursing_event,
                doctor_action=doctor_action,
                gap_time=contradiction['gap_time'],
                contradiction_type=contradiction_type,
                time_diff_hours=time_diff,
                severity='attention',
                matched_rule_id=matched_rule.rule_id if matched_rule else None,
                description=description
            )
            gaps.append(gap)

        return gaps

    def detect_gaps(
        self, timelines: Dict[str, PatientTimeline]
    ) -> List[TypeCGap]:
        """
        检测所有患者时间线中的类型C断层

        Args:
            timelines: 患者时间线字典

        Returns:
            所有类型C断层列表
        """
        self.gaps = []

        for patient_id, timeline in timelines.items():
            patient_gaps = self.detect_gaps_in_timeline(timeline)
            self.gaps.extend(patient_gaps)

        return self.gaps

    def get_gaps_by_patient(
        self, gaps: List[TypeCGap]
    ) -> Dict[str, List[TypeCGap]]:
        """按患者ID分组断层"""
        by_patient: Dict[str, List[TypeCGap]] = {}
        for gap in gaps:
            if gap.patient_id not in by_patient:
                by_patient[gap.patient_id] = []
            by_patient[gap.patient_id].append(gap)
        return by_patient

    def get_gaps_by_department(
        self, gaps: List[TypeCGap]
    ) -> Dict[str, List[TypeCGap]]:
        """按科室分组断层"""
        by_dept: Dict[str, List[TypeCGap]] = {}
        for gap in gaps:
            if gap.department not in by_dept:
                by_dept[gap.department] = []
            by_dept[gap.department].append(gap)
        return by_dept

    def export_gaps_to_dict(self, gaps: List[TypeCGap]) -> List[Dict[str, Any]]:
        """导出断层列表为可序列化格式"""
        return [gap.to_dict() for gap in gaps]

    def get_summary(self, gaps: List[TypeCGap]) -> Dict[str, Any]:
        """获取断层统计摘要"""
        by_patient = self.get_gaps_by_patient(gaps)
        by_dept = self.get_gaps_by_department(gaps)

        contradiction_types = {}
        for gap in gaps:
            ct = gap.contradiction_type
            contradiction_types[ct] = contradiction_types.get(ct, 0) + 1

        return {
            'total_gaps': len(gaps),
            'affected_patients': len(by_patient),
            'affected_departments': len(by_dept),
            'contradiction_types': contradiction_types,
            'by_department': {
                dept: len(gaps_list) for dept, gaps_list in by_dept.items()
            }
        }


def create_type_c_detector() -> TypeCDetector:
    """创建类型C检测器（便捷函数）"""
    rules_engine = GapDetectionRules()
    return TypeCDetector(rules_engine=rules_engine)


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

    # 检测类型C断层
    detector = create_type_c_detector()
    gaps = detector.detect_gaps(timelines)

    print(f"检测到 {len(gaps)} 个类型C断层\n")

    # 统计摘要
    summary = detector.get_summary(gaps)
    print(f"=== 类型C断层统计 ===")
    print(f"总断层数: {summary['total_gaps']}")
    print(f"涉及患者数: {summary['affected_patients']}")
    print(f"涉及科室数: {summary['affected_departments']}")
    print(f"矛盾类型分布: {summary['contradiction_types']}")
    print(f"科室分布: {summary['by_department']}")

    # 打印每个断层详情
    print(f"\n=== 类型C断层详情 ===")
    for gap in gaps:
        print(f"\n[{gap.gap_id}] {gap.patient_id} (床号: {gap.bed_number})")
        print(f"  科室: {gap.department}")
        print(f"  时间矛盾类型: {gap.contradiction_type}")
        print(f"  时间差: {gap.time_diff_hours:.2f}小时")
        print(f"  护理事件: {gap.nursing_event.event_type} @ {gap.nursing_event.event_time}")
        print(f"  医生操作: {gap.doctor_action.event_type} @ {gap.doctor_action.event_time}")
        print(f"  描述: {gap.description}")
        if gap.matched_rule_id:
            print(f"  匹配规则: {gap.matched_rule_id}")