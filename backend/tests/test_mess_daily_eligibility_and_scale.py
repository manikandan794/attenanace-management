import time as time_module
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Admin, Hostel, MessMeal, MessTransaction, Room, Student
from app.services import mess_service
from tests.conftest import admin_headers

IST = ZoneInfo("Asia/Kolkata")


def _new_isolated_scale_session(db_path):
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SessionMaker


def test_daily_eligibility_date_rollover_overnight_and_override_expiry(tmp_path):
    db_file = tmp_path / "mess_daily_rules.db"
    scale_engine, SessionMaker = _new_isolated_scale_session(db_file)
    db = SessionMaker()
    try:
        boys = Hostel(hostel_code="BOYS", hostel_name="Boys Hostel", hostel_type="BOYS")
        girls = Hostel(hostel_code="GIRLS", hostel_name="Girls Hostel", hostel_type="GIRLS")
        db.add_all([boys, girls])
        db.commit()
        db.refresh(boys)
        db.refresh(girls)

        admin_b = Admin(hostel_id=boys.id, username="admin", password_hash="x")
        db.add(admin_b)
        db.commit()
        db.refresh(admin_b)

        room_shared = Room(hostel_id=boys.id, room_number="D-101", floor="1", block="A", capacity=4, active=True)
        room_other = Room(hostel_id=boys.id, room_number="D-102", floor="1", block="A", capacity=4, active=True)
        db.add_all([room_shared, room_other])
        db.commit()
        db.refresh(room_shared)
        db.refresh(room_other)

        # Two students with identical names in the SAME room, plus one girl student
        stu1 = Student(hostel_id=boys.id, register_number="SAME-001", name="Arjun Kumar", room_id=room_shared.id, active=True)
        stu2 = Student(hostel_id=boys.id, register_number="SAME-002", name="Arjun Kumar", room_id=room_shared.id, active=True)
        girl1 = Student(hostel_id=girls.id, register_number="SAME-001", name="Priya Sharma", active=True)
        db.add_all([stu1, stu2, girl1])
        db.commit()
        db.refresh(stu1)
        db.refresh(stu2)
        db.refresh(girl1)

        breakfast = MessMeal(hostel_id=boys.id, name="Breakfast", start_time=dtime(7, 30), end_time=dtime(9, 30), active=True)
        lunch = MessMeal(hostel_id=boys.id, name="Lunch", start_time=dtime(12, 30), end_time=dtime(14, 30), active=True)
        dinner = MessMeal(hostel_id=boys.id, name="Dinner", start_time=dtime(19, 30), end_time=dtime(21, 30), active=True)
        night_supper = MessMeal(hostel_id=boys.id, name="Night Supper", start_time=dtime(22, 30), end_time=dtime(1, 30), active=True)
        g_breakfast = MessMeal(hostel_id=girls.id, name="Breakfast", start_time=dtime(7, 30), end_time=dtime(9, 30), active=True)
        db.add_all([breakfast, lunch, dinner, night_supper, g_breakfast])
        db.commit()
        db.refresh(breakfast)
        db.refresh(lunch)
        db.refresh(dinner)
        db.refresh(night_supper)
        db.refresh(g_breakfast)

        day1_b = datetime(2026, 11, 29, 8, 0, tzinfo=IST)
        day1_l = datetime(2026, 11, 29, 13, 0, tzinfo=IST)
        day1_d = datetime(2026, 11, 29, 20, 0, tzinfo=IST)
        day1_late = datetime(2026, 11, 29, 23, 55, tzinfo=IST)
        day2_early = datetime(2026, 11, 30, 0, 5, tzinfo=IST)
        day2_b = datetime(2026, 11, 30, 8, 0, tzinfo=IST)

        # 1. Active meal resolution on Day 1
        assert mess_service.get_active_meal(db, boys.id, now=day1_b).id == breakfast.id
        assert mess_service.get_active_meal(db, boys.id, now=day1_l).id == lunch.id
        assert mess_service.get_active_meal(db, boys.id, now=day1_d).id == dinner.id

        # 2. Student 1 collects Breakfast once -> second attempt on same date rejected
        r1 = mess_service.record_meal_transaction(db, stu1, breakfast, now=day1_b)
        r1_dup = mess_service.record_meal_transaction(db, stu1, breakfast, now=day1_b)
        assert r1["success"] is True and r1["transaction_date"] == "2026-11-29"
        assert r1_dup["success"] is False and r1_dup["event"] == "MESS_ALREADY_USED"

        # 3. Same Student 1 collects Lunch and Dinner on same date
        assert mess_service.record_meal_transaction(db, stu1, lunch, now=day1_l)["success"] is True
        assert mess_service.record_meal_transaction(db, stu1, dinner, now=day1_d)["success"] is True

        # 4. Student 2 with IDENTICAL name in SAME room collects Breakfast independently!
        r2 = mess_service.record_meal_transaction(db, stu2, breakfast, now=day1_b)
        assert r2["success"] is True

        # Transferring room and updating profile name keeps historical ownership intact on stu1.id
        stu1.room_id = room_other.id
        stu1.name = "Arjun Kumar S"
        db.commit()
        hist_stu1 = mess_service.list_mess_transactions(db, boys.id, student_id=stu1.id)
        hist_stu2 = mess_service.list_mess_transactions(db, boys.id, student_id=stu2.id)
        assert hist_stu1["total"] == 3
        assert hist_stu2["total"] == 1

        # 5. Overnight schedule (22:30 -> 01:30): 23:55 Nov 29 vs 00:05 Nov 30 share Nov 29 shift date!
        assert mess_service.get_active_meal(db, boys.id, now=day1_late).id == night_supper.id
        assert mess_service.get_active_meal(db, boys.id, now=day2_early).id == night_supper.id
        rn1 = mess_service.record_meal_transaction(db, stu1, night_supper, now=day1_late)
        rn2_after_midnight = mess_service.record_meal_transaction(db, stu1, night_supper, now=day2_early)
        assert rn1["success"] is True and rn1["transaction_date"] == "2026-11-29"
        assert rn2_after_midnight["success"] is False and rn2_after_midnight["event"] == "MESS_ALREADY_USED"

        # 6. Timing Override enabled on Nov 29 afternoon (outside scheduled hours):
        #    allows Dinner collection once on Nov 29, rejects second Dinner even while override stays enabled,
        #    and EXPIRES automatically on Nov 30!
        ov_time_day1 = datetime(2026, 11, 29, 16, 0, tzinfo=IST)
        mess_service.enable_mess_override(db, boys.id, admin_b, dinner.id, reason="Test extended dinner", now=ov_time_day1)
        assert mess_service.get_active_meal(db, boys.id, now=ov_time_day1).id == dinner.id
        assert mess_service.record_meal_transaction(db, stu1, dinner, now=ov_time_day1)["event"] == "MESS_ALREADY_USED"

        # Rollover next afternoon Nov 30 16:00 IST -> yesterday's override MUST NOT remain active!
        ov_next_day = datetime(2026, 11, 30, 16, 0, tzinfo=IST)
        assert mess_service.get_active_meal(db, boys.id, now=ov_next_day) is None
        ov_status_next = mess_service.get_override_status(db, boys.id, now=ov_next_day)
        assert ov_status_next["enabled"] is False
        assert ov_status_next["expired"] is True
        assert ov_status_next["display_date"] == "30 November 2026"
        assert ov_status_next["weekday"] == "Monday"

        # 7. Next calendar day (30 November 2026 08:00 IST): Breakfast is eligible again AND Day 1 history intact!
        r_day2 = mess_service.record_meal_transaction(db, stu1, breakfast, now=day2_b)
        assert r_day2["success"] is True and r_day2["transaction_date"] == "2026-11-30"
        assert db.query(MessTransaction).filter(MessTransaction.student_id == stu1.id, MessTransaction.transaction_date == day1_b.date()).count() == 4

        # 8. Daily collection count accuracy on Day 1 vs Day 2 + Boys/Girls isolation
        counts_day1 = {m["name"]: m for m in mess_service.list_meals_with_daily_counts(db, boys.id, now=day1_b)}
        counts_day2 = {m["name"]: m for m in mess_service.list_meals_with_daily_counts(db, boys.id, now=day2_b)}
        assert counts_day1["Breakfast"]["collected_today"] == 2
        assert counts_day1["Breakfast"]["not_collected_today"] == 0
        assert counts_day1["Lunch"]["collected_today"] == 1
        assert counts_day1["Lunch"]["not_collected_today"] == 1
        assert counts_day2["Breakfast"]["collected_today"] == 1
        assert counts_day2["Breakfast"]["not_collected_today"] == 1

        # Girls hostel counts and transactions completely isolated
        counts_girls = {m["name"]: m for m in mess_service.list_meals_with_daily_counts(db, girls.id, now=day1_b)}
        assert counts_girls["Breakfast"]["collected_today"] == 0
        assert counts_girls["Breakfast"]["not_collected_today"] == 1
        assert mess_service.list_mess_transactions(db, girls.id)["total"] == 0
    finally:
        db.close()
        scale_engine.dispose()


def test_1000_students_mess_scale_aggregation_pagination_and_concurrency(tmp_path):
    db_file = tmp_path / "mess_scale_1000.db"
    scale_engine, SessionMaker = _new_isolated_scale_session(db_file)
    db = SessionMaker()
    try:
        boys = Hostel(hostel_code="BOYS", hostel_name="Boys Hostel", hostel_type="BOYS")
        db.add(boys)
        db.commit()
        db.refresh(boys)

        breakfast = MessMeal(hostel_id=boys.id, name="Scale Breakfast", start_time=dtime(7, 0), end_time=dtime(9, 30), active=True)
        lunch = MessMeal(hostel_id=boys.id, name="Scale Lunch", start_time=dtime(12, 0), end_time=dtime(14, 30), active=True)
        db.add_all([breakfast, lunch])
        db.commit()
        db.refresh(breakfast)
        db.refresh(lunch)

        # Bulk-insert 1,000 synthetic students in the separate temp database
        students = [
            Student(
                hostel_id=boys.id,
                register_number=f"SCALE-{i:04d}",
                name=f"Scale Student {i % 50}",  # intentional duplicate names across cohort
                active=True,
            )
            for i in range(1000)
        ]
        db.bulk_save_objects(students, return_defaults=True)
        db.commit()
        student_ids = [r[0] for r in db.query(Student.id).filter(Student.hostel_id == boys.id).all()]
        assert len(student_ids) == 1000

        day1 = datetime(2026, 11, 29, 8, 15, tzinfo=IST)
        # Insert 1,000 Breakfast transactions and 600 Lunch transactions
        txns = [
            MessTransaction(
                hostel_id=boys.id,
                student_id=sid,
                meal_id=breakfast.id,
                transaction_date=day1.date(),
                transaction_time=day1.time(),
                confidence=0.95,
            )
            for sid in student_ids
        ] + [
            MessTransaction(
                hostel_id=boys.id,
                student_id=sid,
                meal_id=lunch.id,
                transaction_date=day1.date(),
                transaction_time=dtime(13, 0),
                confidence=0.95,
            )
            for sid in student_ids[:600]
        ]
        db.bulk_save_objects(txns)
        db.commit()

        # Measure grouped daily counts query with SQL query counter (assert <= 5 SQL queries & fast execution)
        sql_count = {"n": 0}

        def count_sql(_conn, _cur, stmt, _params, _ctx, _many):
            if "SELECT" in stmt.upper():
                sql_count["n"] += 1

        event.listen(scale_engine, "before_cursor_execute", count_sql)
        t0 = time_module.perf_counter()
        try:
            meal_counts = {m["name"]: m for m in mess_service.list_meals_with_daily_counts(db, boys.id, now=day1)}
        finally:
            event.remove(scale_engine, "before_cursor_execute", count_sql)
        counts_ms = (time_module.perf_counter() - t0) * 1000.0

        assert sql_count["n"] <= 5
        assert meal_counts["Scale Breakfast"]["collected_today"] == 1000
        assert meal_counts["Scale Breakfast"]["not_collected_today"] == 0
        assert meal_counts["Scale Lunch"]["collected_today"] == 600
        assert meal_counts["Scale Lunch"]["not_collected_today"] == 400
        assert counts_ms < 500.0

        # Measure paginated history query across 1,600 rows
        t1 = time_module.perf_counter()
        page = mess_service.list_mess_transactions(db, boys.id, limit=50, offset=100)
        page_ms = (time_module.perf_counter() - t1) * 1000.0
        assert page["total"] == 1600
        assert len(page["items"]) == 50
        assert page_ms < 500.0

        # Concurrent duplicate protection for the 601st student racing on Scale Lunch from 4 threads
        race_sid = student_ids[600]

        def attempt_race(_):
            s = SessionMaker()
            try:
                stu_obj = s.query(Student).filter(Student.id == race_sid).first()
                meal_obj = s.query(MessMeal).filter(MessMeal.id == lunch.id).first()
                return mess_service.record_meal_transaction(s, stu_obj, meal_obj, 0.94, now=day1)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(attempt_race, range(4)))

        successes = [o for o in outcomes if o["success"]]
        dups = [o for o in outcomes if not o["success"] and o["event"] == "MESS_ALREADY_USED"]
        assert len(successes) == 1
        assert len(dups) == 3
        assert (
            db.query(MessTransaction)
            .filter(MessTransaction.student_id == race_sid, MessTransaction.meal_id == lunch.id, MessTransaction.transaction_date == day1.date())
            .count()
            == 1
        )
    finally:
        db.close()
        scale_engine.dispose()


def test_mess_api_returns_business_date_counts_and_paginated_transactions(client):
    boys_hdr = admin_headers(client, "BOYS")
    ov = client.get("/api/v1/mess/override/status", headers=boys_hdr)
    assert ov.status_code == 200
    assert ov.json()["display_date"]
    assert ov.json()["weekday"]
    assert ov.json()["business_date"]

    meals_res = client.get("/api/v1/mess/meals", headers=boys_hdr)
    assert meals_res.status_code == 200
    if meals_res.json():
        sample = meals_res.json()[0]
        assert "collected_today" in sample
        assert "not_collected_today" in sample

    tx_res = client.get("/api/v1/mess/transactions?limit=10&offset=0", headers=boys_hdr)
    assert tx_res.status_code == 200
    assert {"total", "limit", "offset", "items"} <= set(tx_res.json().keys())
