"""铁路时刻、运行班次、会话和订单的 SQLAlchemy 持久化模型。"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = 'users'
    __table_args__ = (UniqueConstraint('id_number', name='uq_users_id_number'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    id_number: Mapped[str | None] = mapped_column(String(18))
    display_name: Mapped[str] = mapped_column(String(60))
    password_hash: Mapped[str] = mapped_column(String(255))


class LoginSession(Base):
    __tablename__ = 'login_sessions'

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class Station(Base):
    __tablename__ = 'stations'

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(80), index=True)
    pinyin: Mapped[str] = mapped_column(String(100), index=True)
    initials: Mapped[str] = mapped_column(String(30), index=True)
    longitude: Mapped[float | None]
    latitude: Mapped[float | None]


class Schedule(Base):
    __tablename__ = 'schedules'

    id: Mapped[int] = mapped_column(primary_key=True)
    source_key: Mapped[str] = mapped_column(String(64), unique=True)
    code: Mapped[str] = mapped_column(String(20), index=True)
    category: Mapped[str] = mapped_column(String(30))
    internal_number: Mapped[str | None] = mapped_column(String(60))
    service_days: Mapped[str] = mapped_column(Text)
    source_label: Mapped[str] = mapped_column(String(80))


class ScheduleStop(Base):
    """到发分钟数以模板开行日期零点为原点，可超过 1,440。"""

    __tablename__ = 'schedule_stops'

    schedule_id: Mapped[int] = mapped_column(ForeignKey('schedules.id', ondelete='CASCADE'), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    station_id: Mapped[int] = mapped_column(ForeignKey('stations.id'))
    arrival_minute: Mapped[int | None]
    departure_minute: Mapped[int | None]


class Run(Base):
    __tablename__ = 'runs'
    __table_args__ = (UniqueConstraint('schedule_id', 'service_date', name='uq_run_schedule_date'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey('schedules.id'))
    service_date: Mapped[date] = mapped_column(Date)


class RunStop(Base):
    """将模板分钟数换算为班次日期上的中国标准时间。"""

    __tablename__ = 'run_stops'
    __table_args__ = (Index('ix_run_stops_station_departure', 'station_id', 'departure_at', 'run_id'),)

    run_id: Mapped[int] = mapped_column(ForeignKey('runs.id', ondelete='CASCADE'), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    station_id: Mapped[int] = mapped_column(ForeignKey('stations.id'))
    arrival_at: Mapped[datetime | None] = mapped_column(DateTime)
    departure_at: Mapped[datetime | None] = mapped_column(DateTime)
    estimated_arrival_at: Mapped[datetime | None] = mapped_column(DateTime)


class Inventory(Base):
    """一行表示同一班次、席别和相邻两站之间的可售量与票价。"""

    __tablename__ = 'inventory'
    __table_args__ = (
        CheckConstraint('remaining >= 0', name='ck_inventory_remaining'),
        CheckConstraint('fare_fen >= 0', name='ck_inventory_fare'),
    )

    run_id: Mapped[int] = mapped_column(ForeignKey('runs.id', ondelete='CASCADE'), primary_key=True)
    seat_class: Mapped[str] = mapped_column(String(20), primary_key=True)
    segment_seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    remaining: Mapped[int]
    fare_fen: Mapped[int]


class Draft(Base):
    """记录所属用户、乘车区间和截止时间的可提交草稿。"""

    __tablename__ = 'drafts'
    __table_args__ = (
        ForeignKeyConstraint(['run_id', 'from_seq'], ['run_stops.run_id', 'run_stops.seq']),
        ForeignKeyConstraint(['run_id', 'to_seq'], ['run_stops.run_id', 'run_stops.seq']),
        Index('ix_drafts_origin', 'run_id', 'from_seq'),
        Index('ix_drafts_destination', 'run_id', 'to_seq'),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey('runs.id'))
    from_seq: Mapped[int]
    to_seq: Mapped[int]
    seat_class: Mapped[str] = mapped_column(String(20))
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Order(Base):
    __tablename__ = 'orders'

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    draft_id: Mapped[str] = mapped_column(ForeignKey('drafts.id'), unique=True)
    ticket_fen: Mapped[int]
    insurance_fen: Mapped[int]
    discount_fen: Mapped[int]
    total_fen: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)


class OrderPassenger(Base):
    __tablename__ = 'order_passengers'

    order_id: Mapped[str] = mapped_column(ForeignKey('orders.id', ondelete='CASCADE'), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(40))
    demo_id_tail: Mapped[str] = mapped_column(String(4))
    ticket_type: Mapped[str | None] = mapped_column(String(12))
    ticket_fen: Mapped[int | None]
