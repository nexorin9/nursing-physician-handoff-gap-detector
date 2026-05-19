/**
 * TypeScript/Node.js CLI 彩色报告生成器
 * 从 Python 生成的 JSON 结果文件中读取数据并展示彩色报告
 */

import { Command } from 'commander';
import * as fs from 'fs';
import * as path from 'path';

interface GapReport {
  report_id: string;
  generated_at: string;
  total_gaps: number;
  type_a_count: number;
  type_b_count: number;
  type_c_count: number;
  type_a_gaps: TypeAGap[];
  type_b_gaps: TypeBGap[];
  type_c_gaps: TypeCGap[];
  patient_summary: PatientSummary[];
  department_summary: DepartmentSummary;
  high_risk_patients: HighRiskPatient[];
}

interface TypeAGap {
  gap_id: string;
  gap_type: string;
  patient_id: string;
  bed_number: string;
  department: string;
  gap_time: string;
  severity: string;
  nursing_event_type: string;
  nursing_event_description: string;
  nursing_event_time: string;
  reported_to_doctor: boolean | null;
  doctor_response_recorded: string | null;
  matched_rule_id: string | null;
  description: string;
}

interface TypeBGap {
  gap_id: string;
  gap_type: string;
  patient_id: string;
  bed_number: string;
  department: string;
  gap_time: string;
  severity: string;
  doctor_action_type: string;
  doctor_action_description: string;
  doctor_action_time: string;
  nursing_record_found: boolean | null;
  matched_rule_id: string | null;
  description: string;
}

interface TypeCGap {
  gap_id: string;
  gap_type: string;
  patient_id: string;
  bed_number: string;
  department: string;
  gap_time: string;
  severity: string;
  nursing_time: string;
  doctor_time: string;
  time_difference_hours: number;
  contradiction_type: string;
  contradiction_description: string;
  matched_rule_id: string | null;
}

interface PatientSummary {
  patient_id: string;
  bed_number: string;
  department: string;
  total_gaps: number;
  type_a_count: number;
  type_b_count: number;
  type_c_count: number;
  risk_level: string;
  gap_ids: string[];
}

interface DepartmentSummary {
  [department: string]: {
    type_a: number;
    type_b: number;
    type_c: number;
    total: number;
  };
}

interface HighRiskPatient {
  patient_id: string;
  bed_number: string;
  department: string;
  total_gaps: number;
  risk_level: string;
}

function loadReport(jsonPath: string): GapReport {
  if (!fs.existsSync(jsonPath)) {
    throw new Error(`文件不存在: ${jsonPath}`);
  }
  const content = fs.readFileSync(jsonPath, 'utf-8');
  return JSON.parse(content);
}

function printColoredReport(report: GapReport): void {
  // 导入 chalk（动态）
  const chalk = require('chalk');

  console.log('\n' + '='.repeat(60));
  console.log(chalk.bold.cyan('断层检测报告'));
  console.log(`报告ID: ${report.report_id}`);
  console.log(`生成时间: ${new Date(report.generated_at).toLocaleString('zh-CN')}`);
  console.log('='.repeat(60));

  // 总体统计
  console.log(chalk.bold('\n【总体统计】'));
  console.log(`  类型A（护理记录但医生未处理）: ${chalk.red(report.type_a_count.toString())}`);
  console.log(`  类型B（医生处理但护理未记录）: ${chalk.yellow(report.type_b_count.toString())}`);
  console.log(`  类型C（时间矛盾）: ${chalk.magenta(report.type_c_count.toString())}`);
  console.log(`  ${chalk.bold('总计')}: ${chalk.green(report.total_gaps.toString())}`);

  // 科室分布
  console.log(chalk.bold('\n【科室分布】'));
  const deptSummary = report.department_summary || {};
  for (const [dept, counts] of Object.entries(deptSummary)) {
    const c = counts as { type_a: number; type_b: number; type_c: number; total: number };
    console.log(
      `  ${dept}: 共${chalk.green(c.total.toString())}个断层 ` +
      `(A:${chalk.red(c.type_a.toString())}, B:${chalk.yellow(c.type_b.toString())}, C:${chalk.magenta(c.type_c.toString())})`
    );
  }

  // 高风险患者
  console.log(chalk.bold('\n【高风险患者】(共' + report.high_risk_patients.length + '人)'));
  for (const patient of report.high_risk_patients.slice(0, 10)) {
    const riskStyle = patient.risk_level === 'critical' ? chalk.red : chalk.yellow;
    const riskLabel = patient.risk_level === 'critical' ? '严重' : '注意';
    console.log(
      `  [${riskStyle(riskLabel)}] ${patient.patient_id} ` +
      `(床号:${patient.bed_number}, 科室:${patient.department}) - ${patient.total_gaps}个断层`
    );
  }

  // 断层详情
  if (report.type_a_gaps && report.type_a_gaps.length > 0) {
    console.log(chalk.bold('\n【类型A断层详情】'));
    for (const gap of report.type_a_gaps.slice(0, 5)) {
      console.log(
        `  [${chalk.red('A')}] ${gap.patient_id} | 床号:${gap.bed_number} | ` +
        `护理时间:${gap.nursing_event_time} | 内容:${gap.nursing_event_description}`
      );
    }
  }

  if (report.type_b_gaps && report.type_b_gaps.length > 0) {
    console.log(chalk.bold('\n【类型B断层详情】'));
    for (const gap of report.type_b_gaps.slice(0, 5)) {
      console.log(
        `  [${chalk.yellow('B')}] ${gap.patient_id} | 床号:${gap.bed_number} | ` +
        `查房时间:${gap.doctor_action_time} | 处理:${gap.doctor_action_description}`
      );
    }
  }

  if (report.type_c_gaps && report.type_c_gaps.length > 0) {
    console.log(chalk.bold('\n【类型C断层详情】'));
    for (const gap of report.type_c_gaps.slice(0, 5)) {
      console.log(
        `  [${chalk.magenta('C')}] ${gap.patient_id} | 床号:${gap.bed_number} | ` +
        `护理:${gap.nursing_time} vs 医生:${gap.doctor_time}`
      );
    }
  }

  console.log('\n' + '='.repeat(60));
}

function printPlainReport(report: GapReport): void {
  console.log('\n' + '='.repeat(60));
  console.log(`断层检测报告 - ${report.report_id}`);
  console.log(`生成时间: ${new Date(report.generated_at).toLocaleString('zh-CN')}`);
  console.log('='.repeat(60));

  console.log('\n【总体统计】');
  console.log(`  类型A（护理记录但医生未处理）: ${report.type_a_count}`);
  console.log(`  类型B（医生处理但护理未记录）: ${report.type_b_count}`);
  console.log(`  类型C（时间矛盾）: ${report.type_c_count}`);
  console.log(`  总计: ${report.total_gaps}`);

  console.log('\n【科室分布】');
  const deptSummary = report.department_summary || {};
  for (const [dept, counts] of Object.entries(deptSummary)) {
    const c = counts as { type_a: number; type_b: number; type_c: number; total: number };
    console.log(`  ${dept}: 共${c.total}个断层 (A:${c.type_a}, B:${c.type_b}, C:${c.type_c})`);
  }

  console.log(`\n【高风险患者】(共${report.high_risk_patients.length}人)`);
  for (const patient of report.high_risk_patients.slice(0, 10)) {
    const riskLabel = patient.risk_level === 'critical' ? '严重' : '注意';
    console.log(
      `  [${riskLabel}] ${patient.patient_id} ` +
      `(床号:${patient.bed_number}, 科室:${patient.department}) - ${patient.total_gaps}个断层`
    );
  }

  console.log('\n' + '='.repeat(60));
}

async function main() {
  const program = new Command();

  program
    .name('gap-detector')
    .description('护理交班-医生查房信息断层检测系统 - CLI 彩色报告生成器')
    .version('1.0.0');

  program
    .option('-i, --input <path>', 'Python 生成的检测结果 JSON 文件路径')
    .option('-o, --output <path>', '输出报告到文件')
    .option('--json', '输出原始 JSON 格式报告')
    .option('--no-color', '禁用彩色输出')
    .option('--plain', '使用纯文本格式输出');

  program.parse(process.argv);

  const options = program.opts();

  if (!options.input) {
    console.error('错误: 请指定输入文件路径 (--input)');
    console.error('用法: gap-detector --input <json-file> [--json] [--no-color]');
    process.exit(1);
  }

  try {
    const report = loadReport(options.input);

    if (options.json) {
      // 输出 JSON 格式
      const output = JSON.stringify(report, null, 2);
      if (options.output) {
        fs.writeFileSync(options.output, output, 'utf-8');
        console.log(`报告已保存到: ${options.output}`);
      } else {
        console.log(output);
      }
    } else if (options.plain || options.noColor) {
      // 纯文本格式
      printPlainReport(report);
      if (options.output) {
        const output = JSON.stringify(report, null, 2);
        fs.writeFileSync(options.output, output, 'utf-8');
        console.log(`\n报告已保存到: ${options.output}`);
      }
    } else {
      // 彩色报告
      printColoredReport(report);
      if (options.output) {
        const output = JSON.stringify(report, null, 2);
        fs.writeFileSync(options.output, output, 'utf-8');
        console.log(`\n报告已保存到: ${options.output}`);
      }
    }
  } catch (error) {
    console.error('错误:', (error as Error).message);
    process.exit(1);
  }
}

main().catch((error) => {
  console.error('未预期的错误:', error);
  process.exit(1);
});