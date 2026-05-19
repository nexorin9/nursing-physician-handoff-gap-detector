"""
时序对齐引擎 - 时间链构建
构建每条患者的时间链（护理交班事件 + 医生查房事件按时间排序）
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Any, Optional

from ..data.alignment_engine import PatientTimeline, PatientEvent


@dataclass
class TimelineEvent:
    """时间链事件（带事件类型标签）"""
    patient_id: str
    bed_number: str
    event_time: datetime
    event_category: str  # 'nursing' or 'doctor'
    event_type: str
    event_type_label: str  # 人类可读的事件类型标签
    description: str
    source_record_id: str
    severity: str = 'normal'
    reported_to_doctor: bool = False
    doctor_response: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            'patient_id': self.patient_id,
            'bed_number': self.bed_number,
            'event_time': self.event_time.isoformat(),
            'event_category': self.event_category,
            'event_type': self.event_type,
            'event_type_label': self.event_type_label,
            'description': self.description,
            'source_record_id': self.source_record_id,
            'severity': self.severity,
            'reported_to_doctor': self.reported_to_doctor,
            'doctor_response': self.doctor_response
        }


@dataclass
class PatientChain:
    """患者时间链"""
    patient_id: str
    bed_number: str
    department: str
    events: List[TimelineEvent] = field(default_factory=list)

    def add_event(self, event: TimelineEvent):
        """添加事件并保持时间顺序"""
        self.events.append(event)
        self.events.sort(key=lambda e: e.event_time)

    def get_event_count(self) -> int:
        """获取事件总数"""
        return len(self.events)

    def get_nursing_count(self) -> int:
        """获取护理事件数"""
        return len([e for e in self.events if e.event_category == 'nursing'])

    def get_doctor_count(self) -> int:
        """获取医生事件数"""
        return len([e for e in self.events if e.event_category == 'doctor'])

    def get_time_span_hours(self) -> float:
        """获取时间跨度（小时）"""
        if len(self.events) < 2:
            return 0.0
        time_diff = self.events[-1].event_time - self.events[0].event_time
        return round(time_diff.total_seconds() / 3600, 2)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            'patient_id': self.patient_id,
            'bed_number': self.bed_number,
            'department': self.department,
            'total_events': self.get_event_count(),
            'nursing_events': self.get_nursing_count(),
            'doctor_events': self.get_doctor_count(),
            'time_span_hours': self.get_time_span_hours(),
            'events': [e.to_dict() for e in self.events]
        }


# 事件类型到标签的映射
EVENT_TYPE_LABELS = {
    # 护理事件类型
    '体温异常': '🌡️ 体温异常',
    '血压异常': '🩸 血压异常',
    '血糖异常': '💉 血糖异常',
    '心率异常': '❤️ 心率异常',
    '呼吸异常': '🫁 呼吸异常',
    '疼痛': '😣 疼痛',
    '意识变化': '🧠 意识变化',
    '输液': '💧 输液',
    '特殊处理': '⚕️ 特殊处理',
    '一般观察': '👁️ 一般观察',
    '检验检查': '🔬 检验检查',
    '手术': '🏥 手术',
    '会诊': '👨‍⚕️ 会诊',
    '其他': '📋 其他',
    # 医生事件类型
    '开医嘱': '📝 开医嘱',
    '调整治疗': '🔄 调整治疗',
    '检验检查': '🔍 检验检查',
    '手术': '🏥 手术',
    '会诊': '👥 会诊',
    '查房': '🚶 查房',
    '病情评估': '📊 病情评估',
    '出院': '🏠 出院',
    '入院': '🏨 入院',
}


def get_event_type_label(event_type: str, event_category: str) -> str:
    """获取事件类型的标签"""
    if event_type in EVENT_TYPE_LABELS:
        return EVENT_TYPE_LABELS[event_type]
    # 默认标签
    if event_category == 'nursing':
        return f'📌 {event_type}'
    else:
        return f'📎 {event_type}'


class TemporalChainBuilder:
    """时序对齐引擎 - 时间链构建器"""

    def __init__(self):
        pass

    def build_chain_from_timeline(
        self, timeline: PatientTimeline
    ) -> PatientChain:
        """
        从 PatientTimeline 构建 PatientChain

        Args:
            timeline: 患者时间线（来自 alignment_engine）

        Returns:
            PatientChain: 患者时间链
        """
        chain = PatientChain(
            patient_id=timeline.patient_id,
            bed_number=timeline.bed_number,
            department=timeline.department
        )

        for event in timeline.events:
            # 将 PatientEvent 转换为 TimelineEvent
            timeline_event = TimelineEvent(
                patient_id=event.patient_id,
                bed_number=event.bed_number,
                event_time=event.event_time,
                event_category=event.event_category,
                event_type=event.event_type,
                event_type_label=get_event_type_label(event.event_type, event.event_category),
                description=event.description,
                source_record_id=event.source_record_id,
                severity=event.severity,
                reported_to_doctor=event.reported_to_doctor,
                doctor_response=event.doctor_response
            )
            chain.add_event(timeline_event)

        return chain

    def build_chains_from_timelines(
        self, timelines: Dict[str, PatientTimeline]
    ) -> Dict[str, PatientChain]:
        """
        从多个 PatientTimeline 构建 PatientChain 字典

        Args:
            timelines: 患者时间线字典

        Returns:
            Dict[str, PatientChain]: 以患者ID为键的时间链字典
        """
        chains: Dict[str, PatientChain] = {}
        for patient_id, timeline in timelines.items():
            chains[patient_id] = self.build_chain_from_timeline(timeline)
        return chains

    def export_chains_to_dict(
        self, chains: Dict[str, PatientChain]
    ) -> Dict[str, Any]:
        """
        导出时间链字典为可序列化格式

        Args:
            chains: 时间链字典

        Returns:
            Dict[str, Any]: 可序列化的字典
        """
        result = {}
        for patient_id, chain in chains.items():
            result[patient_id] = chain.to_dict()
        return result

    def print_chain_summary(self, chain: PatientChain) -> str:
        """
        打印时间链摘要（用于调试）

        Args:
            chain: 患者时间链

        Returns:
            str: 格式化的摘要字符串
        """
        lines = [
            f"患者 {chain.patient_id} (床号: {chain.bed_number}, 科室: {chain.department})",
            f"  总事件数: {chain.get_event_count()} (护理: {chain.get_nursing_count()}, 医生: {chain.get_doctor_count()})",
            f"  时间跨度: {chain.get_time_span_hours()} 小时",
            "  事件时间线:"
        ]

        for i, event in enumerate(chain.events, 1):
            cat_icon = '🩺' if event.event_category == 'doctor' else '👩‍⚕️'
            lines.append(
                f"    {i}. [{event.event_time.strftime('%H:%M:%S')}] {cat_icon} {event.event_type_label}"
            )
            lines.append(f"       {event.description[:50]}...")

        return '\n'.join(lines)


if __name__ == "__main__":
    # 简单测试
    from ..data.alignment_engine import AlignmentEngine
    from ..data.nursing_handoff_adapter import generate_sample_nursing_data
    from ..data.doctor_progress_adapter import generate_sample_doctor_data

    # 生成测试数据
    nursing_records = generate_sample_nursing_data()
    doctor_records = generate_sample_doctor_data()

    # 创建对齐引擎并构建时间线
    alignment_engine = AlignmentEngine(window_hours=8)
    timelines = alignment_engine.align_by_patient_id(nursing_records, doctor_records)

    # 构建时间链
    chain_builder = TemporalChainBuilder()
    chains = chain_builder.build_chains_from_timelines(timelines)

    print(f"共有 {len(chains)} 条患者时间链\n")

    for patient_id, chain in chains.items():
        print(chain_builder.print_chain_summary(chain))
        print()