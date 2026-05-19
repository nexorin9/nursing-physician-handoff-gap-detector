"""
断层检测规则引擎
定义断层检测规则类型和配置
"""

from enum import Enum
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Callable
import yaml
import os


class GapType(Enum):
    """断层类型枚举"""
    # 类型A：护理记录了但医生没处理
    TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED = "type_a"
    # 类型B：医生处理了但护理没记录
    TYPE_B_DOCTOR_ACTION_NURSING_MISSED = "type_b"
    # 类型C：双方都记录了但时间矛盾
    TYPE_C_TIME_CONTRADICTION = "type_c"


# 事件类型映射：护理事件 -> 对应医生应处理的事件类型
NURSING_TO_DOCTOR_EVENTS = {
    "体温异常": ["开医嘱", "调整治疗", "病情评估", "检验检查"],
    "血压异常": ["开医嘱", "调整治疗", "病情评估"],
    "血糖异常": ["开医嘱", "调整治疗", "病情评估", "检验检查"],
    "心率异常": ["开医嘱", "病情评估", "会诊"],
    "呼吸异常": ["开医嘱", "调整治疗", "病情评估", "会诊"],
    "疼痛": ["开医嘱", "调整治疗", "病情评估"],
    "意识变化": ["开医嘱", "调整治疗", "病情评估", "会诊", "查房"],
    "输液": ["开医嘱"],  # 护理已执行，医生需开医嘱
    "特殊处理": ["开医嘱", "调整治疗"],
    "一般观察": [],  # 观察类不需要医生处理
    "检验检查": ["开医嘱"],  # 医生需确认检查结果
    "手术": ["手术"],
    "会诊": ["会诊"],
}

# 医生处理措施 -> 可能未记录的护理执行
DOCTOR_TO_NURSING_ACTIONS = {
    "开医嘱": ["输液", "特殊处理", "检验检查", "一般观察"],
    "调整治疗": ["输液", "特殊处理"],
    "检验检查": ["检验检查"],
    "手术": ["特殊处理"],
    "会诊": ["一般观察"],
    "查房": [],
    "病情评估": [],
    "出院": [],
    "入院": ["一般观察"],
}


@dataclass
class GapRule:
    """断层规则定义"""
    rule_id: str
    gap_type: GapType
    description: str
    severity_weight: int  # 严重程度权重（1-5）
    enabled: bool = True
    conditions: Dict[str, Any] = field(default_factory=dict)
    nursing_event_types: List[str] = field(default_factory=list)
    doctor_event_types: List[str] = field(default_factory=list)
    time_window_hours: int = 8  # 时间窗口（小时）
    requires_reported: bool = False  # 是否要求护理记录中标注"已报告医生"


@dataclass
class GapDetectionConfig:
    """断层检测配置"""
    window_hours: int = 8  # 默认时间窗口
    severity_thresholds: Dict[str, int] = field(default_factory=dict)
    rules: List[GapRule] = field(default_factory=list)
    output_format: str = "json"  # json, text
    include_minor_gaps: bool = True  # 是否包含次要断层


class GapDetectionRules:
    """断层检测规则引擎"""

    def __init__(self, config: Optional[GapDetectionConfig] = None):
        self.config = config or self._default_config()
        self._setup_rules()

    def _default_config(self) -> GapDetectionConfig:
        """获取默认配置"""
        return GapDetectionConfig(
            window_hours=8,
            severity_thresholds={
                "critical": 5,
                "attention": 3,
                "normal": 1
            },
            rules=[],
            output_format="json",
            include_minor_gaps=True
        )

    def _setup_rules(self):
        """设置默认规则"""
        if not self.config.rules:
            self.config.rules = self._create_default_rules()

    def _create_default_rules(self) -> List[GapRule]:
        """创建默认规则"""
        return [
            # 类型A规则：护理记录但医生未处理
            GapRule(
                rule_id="type_a_001",
                gap_type=GapType.TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED,
                description="护理记录了异常事件（如发热、血压异常等）并标注已报告医生，但医生查房记录中无对应处理",
                severity_weight=5,
                enabled=True,
                conditions={"requires_reported": True},
                nursing_event_types=["体温异常", "血压异常", "血糖异常", "心率异常", "呼吸异常", "疼痛", "意识变化"],
                doctor_event_types=["开医嘱", "调整治疗", "病情评估", "检验检查", "会诊", "查房"],
                time_window_hours=8,
                requires_reported=True
            ),
            GapRule(
                rule_id="type_a_002",
                gap_type=GapType.TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED,
                description="护理记录了严重异常事件（如意识变化、剧烈疼痛等），即使未标注已报告医生，医生查房记录中也无处理",
                severity_weight=5,
                enabled=True,
                conditions={"severity": ["critical", "attention"]},
                nursing_event_types=["意识变化", "疼痛"],
                doctor_event_types=["开医嘱", "调整治疗", "病情评估", "会诊", "查房"],
                time_window_hours=8,
                requires_reported=False
            ),
            # 类型B规则：医生处理但护理未记录
            GapRule(
                rule_id="type_b_001",
                gap_type=GapType.TYPE_B_DOCTOR_ACTION_NURSING_MISSED,
                description="医生开了新医嘱（如输液、特殊处理），但护理交班记录中无对应执行记录",
                severity_weight=4,
                enabled=True,
                conditions={},
                nursing_event_types=["输液", "特殊处理", "检验检查"],
                doctor_event_types=["开医嘱"],
                time_window_hours=8
            ),
            GapRule(
                rule_id="type_b_002",
                gap_type=GapType.TYPE_B_DOCTOR_ACTION_NURSING_MISSED,
                description="医生下了检验检查医嘱，但护理交班中无相关准备或执行记录",
                severity_weight=3,
                enabled=True,
                conditions={},
                nursing_event_types=["检验检查"],
                doctor_event_types=["开医嘱", "检验检查"],
                time_window_hours=8
            ),
            # 类型C规则：时间矛盾
            GapRule(
                rule_id="type_c_001",
                gap_type=GapType.TYPE_C_TIME_CONTRADICTION,
                description="护理记录了异常并报告医生，但医生处理记录时间早于护理报告时间（时间逻辑倒置）",
                severity_weight=4,
                enabled=True,
                conditions={},
                nursing_event_types=["体温异常", "血压异常", "血糖异常", "心率异常", "呼吸异常", "疼痛", "意识变化"],
                doctor_event_types=["开医嘱", "调整治疗", "病情评估"],
                time_window_hours=8
            ),
            GapRule(
                rule_id="type_c_002",
                gap_type=GapType.TYPE_C_TIME_CONTRADICTION,
                description="医生记录了处理措施，但护理记录时间晚于医生处理时间超过合理范围（护理滞后记录）",
                severity_weight=3,
                enabled=True,
                conditions={"max_time_gap_hours": 4},
                nursing_event_types=["输液", "特殊处理", "一般观察"],
                doctor_event_types=["开医嘱", "调整治疗"],
                time_window_hours=8
            ),
        ]

    def load_config_from_yaml(self, yaml_path: str) -> GapDetectionConfig:
        """从YAML文件加载配置"""
        if not os.path.exists(yaml_path):
            raise FileNotFoundError(f"配置文件不存在: {yaml_path}")

        with open(yaml_path, 'r', encoding='utf-8') as f:
            config_data = yaml.safe_load(f)

        # 解析规则
        rules = []
        for rule_data in config_data.get('rules', []):
            gap_type_str = rule_data.get('gap_type', 'type_a')
            if gap_type_str == 'type_a':
                gap_type = GapType.TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED
            elif gap_type_str == 'type_b':
                gap_type = GapType.TYPE_B_DOCTOR_ACTION_NURSING_MISSED
            elif gap_type_str == 'type_c':
                gap_type = GapType.TYPE_C_TIME_CONTRADICTION
            else:
                gap_type = GapType.TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED

            rule = GapRule(
                rule_id=rule_data.get('rule_id', ''),
                gap_type=gap_type,
                description=rule_data.get('description', ''),
                severity_weight=rule_data.get('severity_weight', 3),
                enabled=rule_data.get('enabled', True),
                conditions=rule_data.get('conditions', {}),
                nursing_event_types=rule_data.get('nursing_event_types', []),
                doctor_event_types=rule_data.get('doctor_event_types', []),
                time_window_hours=rule_data.get('time_window_hours', 8),
                requires_reported=rule_data.get('requires_reported', False)
            )
            rules.append(rule)

        return GapDetectionConfig(
            window_hours=config_data.get('window_hours', 8),
            severity_thresholds=config_data.get('severity_thresholds', {}),
            rules=rules,
            output_format=config_data.get('output_format', 'json'),
            include_minor_gaps=config_data.get('include_minor_gaps', True)
        )

    def save_config_to_yaml(self, config: GapDetectionConfig, yaml_path: str):
        """保存配置到YAML文件"""
        config_data = {
            'window_hours': config.window_hours,
            'severity_thresholds': config.severity_thresholds,
            'output_format': config.output_format,
            'include_minor_gaps': config.include_minor_gaps,
            'rules': []
        }

        for rule in config.rules:
            gap_type_str = rule.gap_type.value
            rule_data = {
                'rule_id': rule.rule_id,
                'gap_type': gap_type_str,
                'description': rule.description,
                'severity_weight': rule.severity_weight,
                'enabled': rule.enabled,
                'conditions': rule.conditions,
                'nursing_event_types': rule.nursing_event_types,
                'doctor_event_types': rule.doctor_event_types,
                'time_window_hours': rule.time_window_hours,
                'requires_reported': rule.requires_reported
            }
            config_data['rules'].append(rule_data)

        with open(yaml_path, 'w', encoding='utf-8') as f:
            yaml.dump(config_data, f, allow_unicode=True, default_flow_style=False)

    def get_enabled_rules(self, gap_type: Optional[GapType] = None) -> List[GapRule]:
        """获取启用的规则"""
        rules = [r for r in self.config.rules if r.enabled]
        if gap_type:
            rules = [r for r in rules if r.gap_type == gap_type]
        return rules

    def match_rule(
        self,
        nursing_event_type: str,
        doctor_event_types: List[str],
        gap_type: GapType,
        **context
    ) -> Optional[GapRule]:
        """
        匹配适用的规则

        Args:
            nursing_event_type: 护理事件类型
            doctor_event_types: 医生事件类型列表
            gap_type: 断层类型
            **context: 额外上下文（severity, reported_to_doctor等）

        Returns:
            匹配的规则，若无匹配返回None
        """
        rules = self.get_enabled_rules(gap_type)

        for rule in rules:
            # 检查护理事件类型是否匹配
            if nursing_event_type not in rule.nursing_event_types:
                continue

            # 检查严重程度条件
            if 'severity' in rule.conditions:
                event_severity = context.get('severity', 'normal')
                if event_severity not in rule.conditions['severity']:
                    continue

            # 检查requires_reported条件
            if rule.requires_reported:
                if not context.get('reported_to_doctor', False):
                    continue

            # 对于类型B，还需要检查医生事件类型
            if gap_type == GapType.TYPE_B_DOCTOR_ACTION_NURSING_MISSED:
                if not any(dt in rule.doctor_event_types for dt in doctor_event_types):
                    continue

            return rule

        return None

    def get_gap_type_label(self, gap_type: GapType) -> str:
        """获取断层类型的标签"""
        labels = {
            GapType.TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED: "类型A：护理记录但医生未处理",
            GapType.TYPE_B_DOCTOR_ACTION_NURSING_MISSED: "类型B：医生处理但护理未记录",
            GapType.TYPE_C_TIME_CONTRADICTION: "类型C：时间矛盾",
        }
        return labels.get(gap_type, "未知类型")

    def export_rules_summary(self) -> List[Dict[str, Any]]:
        """导出规则摘要"""
        summary = []
        for rule in self.config.rules:
            summary.append({
                'rule_id': rule.rule_id,
                'gap_type': rule.gap_type.value,
                'gap_type_label': self.get_gap_type_label(rule.gap_type),
                'description': rule.description,
                'severity_weight': rule.severity_weight,
                'enabled': rule.enabled,
                'nursing_event_types': rule.nursing_event_types,
                'doctor_event_types': rule.doctor_event_types,
            })
        return summary


def create_default_rules_yaml(output_path: str = "gap_detection_rules.yaml"):
    """创建默认规则YAML文件（示例）"""
    rules_engine = GapDetectionRules()
    default_config = GapDetectionRules().config
    rules_engine.save_config_to_yaml(default_config, output_path)
    print(f"默认规则配置已保存到: {output_path}")


if __name__ == "__main__":
    # 测试：生成默认配置
    from data.alignment_engine import AlignmentEngine
    from data.nursing_handoff_adapter import generate_sample_nursing_data
    from data.doctor_progress_adapter import generate_sample_doctor_data

    rules_engine = GapDetectionRules()

    # 打印规则摘要
    print("=== 断层检测规则 ===\n")
    summary = rules_engine.export_rules_summary()
    for item in summary:
        print(f"规则ID: {item['rule_id']}")
        print(f"  类型: {item['gap_type_label']}")
        print(f"  描述: {item['description']}")
        print(f"  严重权重: {item['severity_weight']}")
        print(f"  护理事件: {item['nursing_event_types']}")
        print(f"  医生事件: {item['doctor_event_types']}")
        print()

    # 测试规则匹配
    print("\n=== 规则匹配测试 ===")
    matched = rules_engine.match_rule(
        nursing_event_type="体温异常",
        doctor_event_types=["开医嘱", "调整治疗"],
        gap_type=GapType.TYPE_A_NURSING_RECORDED_DOCTOR_IGNORED,
        reported_to_doctor=True,
        severity="attention"
    )
    if matched:
        print(f"匹配到规则: {matched.rule_id} - {matched.description}")
    else:
        print("未匹配到规则")

    # 保存默认配置到YAML
    rules_engine.save_config_to_yaml(rules_engine.config, "gap_detection_rules.yaml")
    print("\n配置已保存到 gap_detection_rules.yaml")