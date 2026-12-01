from datetime import date, datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, UniqueConstraint

db = SQLAlchemy()


class Vehicle(db.Model):
    __tablename__ = "vehicles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    type = db.Column(db.String(20), nullable=False)  # 'bus' or 'van'
    total_seats = db.Column(db.Integer, nullable=False)
    left_columns = db.Column(db.Integer, nullable=False)
    right_columns = db.Column(db.Integer, nullable=False)

    seats = db.relationship("Seat", backref="vehicle", cascade="all, delete-orphan", lazy=True)
    trips = db.relationship("Trip", backref="vehicle", lazy=True)


class Seat(db.Model):
    __tablename__ = "seats"

    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False)
    number = db.Column(db.String(10), nullable=False)  # Ex: '01', '02', 'AUX'
    seat_type = db.Column(db.String(20), nullable=False, default="standard")  # 'standard' or 'driver_side'
    row = db.Column(db.Integer, nullable=False)     # Y position (0 = front/driver row)
    column = db.Column(db.Integer, nullable=False)  # X position (CSS Grid)

    __table_args__ = (
        UniqueConstraint("vehicle_id", "number", name="uq_vehicle_seat_number"),
        UniqueConstraint("vehicle_id", "row", "column", name="uq_vehicle_seat_position"),
    )


class Trip(db.Model):
    __tablename__ = "trips"

    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicles.id"), nullable=False)
    description = db.Column(db.String(100), nullable=False)
    trip_date = db.Column(db.Date, nullable=False, default=date.today)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    bookings = db.relationship("Booking", backref="trip", cascade="all, delete-orphan", lazy=True)


class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False)
    seat_id = db.Column(db.Integer, db.ForeignKey("seats.id"), nullable=False)
    passenger_name = db.Column(db.String(120), nullable=True)
    passenger_contact = db.Column(db.String(50), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="occupied")  # 'occupied' or 'blocked'
    updated_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    seat = db.relationship("Seat")

    __table_args__ = (
        UniqueConstraint("trip_id", "seat_id", name="uq_trip_seat_booking"),
        CheckConstraint(
            "(status = 'occupied' AND passenger_name IS NOT NULL AND TRIM(passenger_name) <> '') "
            "OR (status = 'blocked')",
            name="chk_booking_status_name",
        ),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "trip_id": self.trip_id,
            "seat_id": self.seat_id,
            "passenger_name": self.passenger_name,
            "passenger_contact": self.passenger_contact,
            "notes": self.notes,
            "status": self.status,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }