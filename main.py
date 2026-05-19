#!/usr/bin/env python3
"""
护理交班-医生查房信息断层检测系统
主入口脚本
整合数据适配层、时序对齐引擎、断层检测规则引擎和CLI报告生成器
"""

import argparse
import sys
import logging
from pathlib import Path
from typing import Optional

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# 版本信息
__version__ = "1.0.0"


def run_detection(
    nursing_data_path: Optional[str] = None,
    doctor_data_path: Optional[str] = None,
    output_path: Optional[str] = None,
    window_hours: int = 8,
    use_json: bool = False
):
    """
    运行断层检测流程

    Args:
        nursing_data_path: 护理交班数据文件路径
        doctor_data_path: 医生查房数据文件路径
        output_path: 输出文件路径
        window_hours: 时间窗口大小（小时）
        use_json: 是否输出JSON格式
    """
    from src.data.nursing_handoff_adapter import NursingHandoffAdapter, generate_sample_nursing_data
    from src.data.doctor_progress_adapter import DoctorProgressAdapter, generate_sample_doctor_data
    from src.data.alignment_engine import AlignmentEngine
    from src.engine.gap_report_generator import GapReportGenerator
    from src.cli.cli_reporter import ColoredReporter
    import json

    logger.info("开始断层检测...")

    # 读取或生成数据
    if nursing_data_path and doctor_data_path:
        logger.info(f"加载护理交班数据: {nursing_data_path}")
        logger.info(f"加载医生查房数据: {doctor_data_path}")

        nursing_adapter = NursingHandoffAdapter()
        doctor_adapter = DoctorProgressAdapter()

        try:
            nursing_records = nursing_adapter.load_from_file(nursing_data_path)
            doctor_records = doctor_adapter.load_from_file(doctor_data_path)
            logger.info(f"成功加载 {len(nursing_records)} 条护理交班记录")
            logger.info(f"成功加载 {len(doctor_records)} 条医生查房记录")
        except Exception as e:
            logger.error(f"数据加载失败: {e}")
            raise
    else:
        logger.info("使用模拟数据进行检测")
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()
        logger.info(f"生成模拟数据: {len(nursing_records)} 条护理交班记录, {len(doctor_records)} 条医生查房记录")

    # 对齐数据
    logger.info(f"执行患者时间线对齐 (窗口: {window_hours} 小时)...")
    alignment_engine = AlignmentEngine(window_hours=window_hours)
    timelines = alignment_engine.align_by_patient_id(nursing_records, doctor_records)
    logger.info(f"成功构建 {len(timelines)} 位患者的时间线")

    # 生成报告
    logger.info("生成断层检测报告...")
    report_generator = GapReportGenerator(window_hours=window_hours)
    report = report_generator.generate_report(timelines)
    logger.info(f"检测到 {report.total_gaps} 个断层")

    # 输出报告
    if use_json:
        output_data = report.to_dict()
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            logger.info(f"报告已保存到: {output_path}")
        else:
            print(json.dumps(output_data, ensure_ascii=False, indent=2))
    else:
        # 彩色报告输出
        reporter = ColoredReporter()
        reporter.print_report(report, use_color=True)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
            logger.info(f"报告已保存到: {output_path}")

    return report


def main():
    """CLI 主入口"""
    parser = argparse.ArgumentParser(
        description='护理交班-医生查房信息断层检测系统',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  # 使用模拟数据运行
  python main.py

  # 使用指定数据文件运行
  python main.py --nursing data/nursing.json --doctor data/doctor.json

  # 输出JSON格式报告
  python main.py --nursing data/nursing.json --doctor data/doctor.json --json

  # 保存报告到文件
  python main.py --nursing data/nursing.json --doctor data/doctor.json --output report.json
        '''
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
        '--output',
        type=str,
        help='输出报告到文件'
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='输出 JSON 格式报告'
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
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='显示详细日志'
    )

    args = parser.parse_args()

    # 设置日志级别
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # 版本信息
    if args.version:
        print(f"护理交班-医生查房信息断层检测系统 v{__version__}")
        print("Nursing-Physician Handoff Gap Detector")
        return 0

    # 运行检测
    try:
        run_detection(
            nursing_data_path=args.nursing,
            doctor_data_path=args.doctor,
            output_path=args.output,
            window_hours=args.window_hours,
            use_json=args.json
        )
        return 0
    except Exception as e:
        logger.error(f"检测过程失败: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())