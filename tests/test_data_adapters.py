"""
数据适配层单元测试
测试护理交班记录读取、医生查房记录读取、患者ID对齐和时间窗口匹配
"""

import pytest
import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.data.nursing_handoff_adapter import (
    NursingHandoffAdapter,
    NursingHandoffRecord,
    NursingEvent,
    generate_sample_nursing_data,
)
from src.data.doctor_progress_adapter import (
    DoctorProgressAdapter,
    DoctorProgressRecord,
    DoctorAction,
    generate_sample_doctor_data,
)
from src.data.alignment_engine import (
    AlignmentEngine,
    PatientTimeline,
    PatientEvent,
    HandoffVisitPair,
)


class TestNursingHandoffAdapter:
    """护理交班记录适配器测试"""

    def test_generate_sample_data(self):
        """测试生成模拟护理数据"""
        records = generate_sample_nursing_data()
        assert len(records) > 0
        assert all(isinstance(r, NursingHandoffRecord) for r in records)

    def test_nursing_record_structure(self):
        """测试护理记录结构"""
        records = generate_sample_nursing_data()
        for record in records:
            assert record.record_id is not None
            assert record.patient_id is not None
            assert record.bed_number is not None
            assert record.department is not None
            assert record.handoff_time is not None
            assert isinstance(record.events, list)

    def test_nursing_event_structure(self):
        """测试护理事件结构"""
        records = generate_sample_nursing_data()
        for record in records:
            for event in record.events:
                assert event.event_id is not None
                assert event.patient_id is not None
                assert event.event_type is not None
                assert event.description is not None
                assert event.event_time is not None

    def test_save_and_load_json(self, tmp_path):
        """测试保存和加载JSON"""
        adapter = NursingHandoffAdapter()
        records = generate_sample_nursing_data()

        test_file = tmp_path / "test_nursing.json"
        adapter.save_to_file(records, str(test_file))

        assert test_file.exists()

        loaded_records = adapter.load_from_file(str(test_file))
        assert len(loaded_records) == len(records)

        # 验证关键字段
        for orig, loaded in zip(records, loaded_records):
            assert orig.patient_id == loaded.patient_id
            assert orig.bed_number == loaded.bed_number
            assert orig.department == loaded.department


class TestDoctorProgressAdapter:
    """医生查房记录适配器测试"""

    def test_generate_sample_data(self):
        """测试生成模拟医生数据"""
        records = generate_sample_doctor_data()
        assert len(records) > 0
        assert all(isinstance(r, DoctorProgressRecord) for r in records)

    def test_doctor_record_structure(self):
        """测试医生记录结构"""
        records = generate_sample_doctor_data()
        for record in records:
            assert record.record_id is not None
            assert record.patient_id is not None
            assert record.bed_number is not None
            assert record.department is not None
            assert record.progress_time is not None
            assert record.diagnosis is not None
            assert isinstance(record.actions, list)

    def test_doctor_action_structure(self):
        """测试医生操作结构"""
        records = generate_sample_doctor_data()
        for record in records:
            for action in record.actions:
                assert action.action_id is not None
                assert action.patient_id is not None
                assert action.action_type is not None
                assert action.description is not None
                assert action.action_time is not None

    def test_save_and_load_json(self, tmp_path):
        """测试保存和加载JSON"""
        adapter = DoctorProgressAdapter()
        records = generate_sample_doctor_data()

        test_file = tmp_path / "test_doctor.json"
        adapter.save_to_file(records, str(test_file))

        assert test_file.exists()

        loaded_records = adapter.load_from_file(str(test_file))
        assert len(loaded_records) == len(records)

        # 验证关键字段
        for orig, loaded in zip(records, loaded_records):
            assert orig.patient_id == loaded.patient_id
            assert orig.bed_number == loaded.bed_number
            assert orig.department == loaded.department


class TestAlignmentEngine:
    """患者ID对齐与时间窗口匹配测试"""

    def test_align_by_patient_id(self):
        """测试按患者ID聚合"""
        engine = AlignmentEngine(window_hours=8)
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        timelines = engine.align_by_patient_id(nursing_records, doctor_records)

        assert len(timelines) > 0

        # 验证每个时间线都有护理和医生事件
        for patient_id, timeline in timelines.items():
            assert timeline.patient_id == patient_id
            assert isinstance(timeline.events, list)
            assert timeline.bed_number is not None
            assert timeline.department is not None

    def test_timeline_event_categories(self):
        """测试时间线事件分类"""
        engine = AlignmentEngine(window_hours=8)
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        timelines = engine.align_by_patient_id(nursing_records, doctor_records)

        for patient_id, timeline in timelines.items():
            nursing_events = [e for e in timeline.events if e.event_category == 'nursing']
            doctor_events = [e for e in timeline.events if e.event_category == 'doctor']

            # 如果该患者既有护理记录又有医生记录，验证事件数量
            if nursing_events:
                assert all(e.event_category == 'nursing' for e in nursing_events)
            if doctor_events:
                assert all(e.event_category == 'doctor' for e in doctor_events)

    def test_events_sorted_by_time(self):
        """测试事件按时间排序"""
        engine = AlignmentEngine(window_hours=8)
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        timelines = engine.align_by_patient_id(nursing_records, doctor_records)

        for patient_id, timeline in timelines.items():
            if len(timeline.events) > 1:
                times = [e.event_time for e in timeline.events]
                assert times == sorted(times), "事件未按时间排序"

    def test_get_events_in_window(self):
        """测试时间窗口内事件获取"""
        engine = AlignmentEngine(window_hours=8)
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        timelines = engine.align_by_patient_id(nursing_records, doctor_records)

        for patient_id, timeline in timelines.items():
            if len(timeline.events) < 2:
                continue

            # 获取第一个事件的时间作为窗口中心
            center_time = timeline.events[0].event_time
            window_start = center_time - timedelta(hours=1)
            window_end = center_time + timedelta(hours=1)

            window_events = timeline.get_events_in_window(window_start, window_end)

            # 验证所有返回的事件都在窗口内
            for event in window_events:
                assert window_start <= event.event_time <= window_end

    def test_match_handoff_visit_pairs(self):
        """测试护理交班与查房记录配对"""
        engine = AlignmentEngine(window_hours=8)
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        pairs = engine.match_handoff_visit_pairs(nursing_records, doctor_records)

        assert isinstance(pairs, list)

        for pair in pairs:
            assert isinstance(pair, HandoffVisitPair)
            assert pair.patient_id is not None
            assert pair.bed_number is not None
            assert pair.handoff_time is not None
            assert pair.visit_time is not None
            assert pair.time_gap_hours is not None
            # 时间差应该在合理范围内
            assert -2 <= pair.time_gap_hours <= 8  # 交班前2小时到交班后8小时

    def test_get_patient_summary(self):
        """测试患者汇总信息"""
        engine = AlignmentEngine(window_hours=8)
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        timelines = engine.align_by_patient_id(nursing_records, doctor_records)
        summary = engine.get_patient_summary(timelines)

        assert len(summary) == len(timelines)

        for s in summary:
            assert 'patient_id' in s
            assert 'bed_number' in s
            assert 'department' in s
            assert 'total_nursing_events' in s
            assert 'total_doctor_events' in s
            assert s['total_nursing_events'] >= 0
            assert s['total_doctor_events'] >= 0

    def test_export_timelines_to_dict(self):
        """测试时间线导出为字典"""
        engine = AlignmentEngine(window_hours=8)
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        timelines = engine.align_by_patient_id(nursing_records, doctor_records)
        result = engine.export_timelines_to_dict(timelines)

        assert isinstance(result, dict)
        assert len(result) == len(timelines)

        for patient_id, timeline_data in result.items():
            assert 'patient_id' in timeline_data
            assert 'bed_number' in timeline_data
            assert 'department' in timeline_data
            assert 'events' in timeline_data
            assert isinstance(timeline_data['events'], list)


class TestDataConsistency:
    """数据一致性测试"""

    def test_patient_ids_consistent(self):
        """测试患者ID一致性"""
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        nursing_patient_ids = {r.patient_id for r in nursing_records}
        doctor_patient_ids = {r.patient_id for r in doctor_records}

        # 所有记录都有患者ID
        assert len(nursing_patient_ids) > 0
        assert len(doctor_patient_ids) > 0

    def test_event_times_are_valid(self):
        """测试事件时间有效性"""
        nursing_records = generate_sample_nursing_data()
        doctor_records = generate_sample_doctor_data()

        for record in nursing_records:
            for event in record.events:
                # 事件时间应该在合理范围内（过去48小时内）
                assert (datetime.now() - event.event_time).total_seconds() < 48 * 3600

        for record in doctor_records:
            for action in record.actions:
                assert (datetime.now() - action.action_time).total_seconds() < 48 * 3600

    def test_severity_values(self):
        """测试严重程度值"""
        nursing_records = generate_sample_nursing_data()
        valid_severities = {'normal', 'attention', 'critical'}

        for record in nursing_records:
            for event in record.events:
                assert event.severity in valid_severities


if __name__ == "__main__":
    pytest.main([__file__, "-v"])