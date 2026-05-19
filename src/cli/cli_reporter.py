"""
Python CLI 彩色报告生成器
使用 Rich 库输出彩色报告，展示断层检测结果摘要
支持 --json 和 --colored 两种输出模式
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

from ..engine.gap_report_generator import GapReportGenerator, GapReport
from ..data.alignment_engine import AlignmentEngine
from ..data.nursing_handoff_adapter import NursingHandoffAdapter, generate_sample_nursing_data
from ..data.doctor_progress_adapter import DoctorProgressAdapter, generate_sample_doctor_data
from ..engine.temporal_chain_builder import TemporalChainBuilder


class ColoredReporter:
    """彩色报告生成器"""

    def __init__(self, console: Optional[Any] = None):
        self.console = console or Console()

    def print_report(self, report: GapReport, use_color: bool = True):
        """打印完整报告"""
        if not RICH_AVAILABLE or not use_color:
            self._print_plain_report(report)
            return

        self._print_rich_report(report)

    def _print_rich_report(self, report: GapReport):
        """使用 Rich 打印彩色报告"""
        # 标题面板
        title_panel = Panel(
            f"[bold cyan]断层检测报告[/bold cyan]\n"
            f"报告ID: {report.report_id}\n"
            f"生成时间: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}",
            box=box.ROUNDED,
            expand=False
        )
        self.console.print(title_panel)

        # 总体统计表
        stats_table = Table(title="【总体统计】", box=box.SIMPLE)
        stats_table.add_column("类型", style="cyan")
        stats_table.add_column("数量", style="magenta", justify="right")
        stats_table.add_column("说明", style="white")

        stats_table.add_row(
            "类型A",
            str(len(report.type_a_gaps)),
            "护理记录但医生未处理"
        )
        stats_table.add_row(
            "类型B",
            str(len(report.type_b_gaps)),
            "医生处理但护理未记录"
        )
        stats_table.add_row(
            "类型C",
            str(len(report.type_c_gaps)),
            "时间矛盾"
        )
        stats_table.add_row(
            "[bold]总计[/bold]",
            f"[bold]{report.total_gaps}[/bold]",
            ""
        )

        self.console.print(stats_table)
        self.console.print()

        # 科室分布表
        if report.department_summary:
            dept_table = Table(title="【科室分布】", box=box.SIMPLE)
            dept_table.add_column("科室", style="cyan")
            dept_table.add_column("类型A", style="red", justify="right")
            dept_table.add_column("类型B", style="yellow", justify="right")
            dept_table.add_column("类型C", style="magenta", justify="right")
            dept_table.add_column("总计", style="green", justify="right")

            for dept, counts in report.department_summary.items():
                dept_table.add_row(
                    dept,
                    str(counts.get('type_a', 0)),
                    str(counts.get('type_b', 0)),
                    str(counts.get('type_c', 0)),
                    str(counts.get('total', 0))
                )

            self.console.print(dept_table)
            self.console.print()

        # 高风险患者表
        if report.high_risk_patients:
            risk_table = Table(title="【高风险患者】", box=box.SIMPLE)
            risk_table.add_column("风险等级", style="cyan")
            risk_table.add_column("患者ID", style="white")
            risk_table.add_column("床号", style="white")
            risk_table.add_column("科室", style="white")
            risk_table.add_column("断层数", style="magenta", justify="right")

            for patient in report.high_risk_patients[:10]:
                risk_level = patient['risk_level']
                risk_style = "red" if risk_level == 'critical' else "yellow"
                risk_label = "严重" if risk_level == 'critical' else "注意"

                risk_table.add_row(
                    f"[{risk_style}]{risk_label}[/{risk_style}]",
                    patient['patient_id'],
                    patient['bed_number'],
                    patient['department'],
                    str(patient['total_gaps'])
                )

            self.console.print(risk_table)

    def _print_plain_report(self, report: GapReport):
        """打印普通文本报告"""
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
            print(f"  {dept}: 共{counts.get('total', 0)}个断层 "
                  f"(A:{counts.get('type_a', 0)}, B:{counts.get('type_b', 0)}, C:{counts.get('type_c', 0)})")

        print(f"\n【高风险患者】(共{len(report.high_risk_patients)}人)")
        for patient in report.high_risk_patients[:10]:
            risk_label = "严重" if patient['risk_level'] == 'critical' else "注意"
            print(f"  [{risk_label}] {patient['patient_id']} "
                  f"(床号:{patient['bed_number']}, 科室:{patient['department']}) "
                  f"- {patient['total_gaps']}个断层")

        print("\n" + "=" * 60)


def load_report_from_json(json_path: str) -> Dict[str, Any]:
    """从 JSON 文件加载报告数据"""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def run_detection(
    nursing_data_path: Optional[str] = None,
    doctor_data_path: Optional[str] = None,
    window_hours: int = 8
) -> GapReport:
    """
    运行断层检测

    Args:
        nursing_data_path: 护理交班数据文件路径
        doctor_data_path: 医生查房数据文件路径
        window_hours: 时间窗口大小

    Returns:
        GapReport: 断层报告
    """
    # 读取或生成数据
    if nursing_data_path and doctor_data_path:
        nursing_adapter = NursingHandoffAdapter()
        doctor_adapter = DoctorProgressAdapter()
        nursing_records = nursing_adapter.load_from_file(nursing_data_path)
        doctor_records = doctor_adapter.load_from_file(doctor_data_path)
    else:
        # 使用模拟数据
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

    # 对齐数据
    alignment_engine = AlignmentEngine(window_hours=window_hours)
    timelines = alignment_engine.align_by_patient_id(nursing_records, doctor_records)

    # 生成报告
    report_generator = GapReportGenerator(window_hours=window_hours)
    report = report_generator.generate_report(timelines)

    return report


def main():
    """CLI 主入口"""
    parser = argparse.ArgumentParser(
        description='护理交班-医生查房信息断层检测系统 - CLI 彩色报告',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument(
        '--nursing',
        type=str,
        help='护理交班数据 JSON 文件路径'
    )
    parser.add_argument(
        '--doctor',
        type=str,
        help='医生查房数据 JSON 文件路径'
    )
    parser.add_argument(
        '--input',
        type=str,
        help='预生成的检测结果 JSON 文件（跳过检测流程）'
    )
    parser.add_argument(
        '--output',
        type=str,
        help='输出报告到 JSON 文件'
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='输出原始 JSON 格式报告'
    )
    parser.add_argument(
        '--no-color',
        action='store_true',
        help='禁用彩色输出'
    )
    parser.add_argument(
        '--window-hours',
        type=int,
        default=8,
        help='时间窗口大小（小时），默认 8'
    )
    parser.add_argument(
        '--version',
        action='store_true',
        help='显示版本信息'
    )

    args = parser.parse_args()

    # 版本信息
    if args.version:
        print("护理交班-医生查房信息断层检测系统 v1.0.0")
        print("Nursing-Physician Handoff Gap Detector CLI")
        return 0

    # 加载预生成报告
    if args.input:
        try:
            report_data = load_report_from_json(args.input)
            # 创建简化的报告对象用于显示
            report = GapReport(
                report_id=report_data.get('report_id', 'UNKNOWN'),
                generated_at=datetime.fromisoformat(report_data.get('generated_at', datetime.now().isoformat())),
                total_gaps=report_data.get('total_gaps', 0),
                type_a_gaps=report_data.get('type_a_gaps', []),
                type_b_gaps=report_data.get('type_b_gaps', []),
                type_c_gaps=report_data.get('type_c_gaps', []),
                patient_summary=report_data.get('patient_summary', []),
                department_summary=report_data.get('department_summary', {}),
                high_risk_patients=report_data.get('high_risk_patients', [])
            )
        except Exception as e:
            print(f"错误: 无法加载报告文件 - {e}", file=sys.stderr)
            return 1
    else:
        # 运行检测
        try:
            report = run_detection(
                nursing_data_path=args.nursing,
                doctor_data_path=args.doctor,
                window_hours=args.window_hours
            )
        except Exception as e:
            print(f"错误: 检测过程失败 - {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            return 1

    # 输出报告
    if args.json:
        # 输出 JSON 格式
        output_data = report.to_dict()
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            print(f"报告已保存到: {args.output}")
        else:
            print(json.dumps(output_data, ensure_ascii=False, indent=2))
    else:
        # 输出彩色报告
        use_color = not args.no_color
        reporter = ColoredReporter()
        reporter.print_report(report, use_color=use_color)

        # 保存到文件
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
            print(f"\n报告已保存到: {args.output}")

    return 0


if __name__ == "__main__":
    sys.exit(main())