from datetime import date
import pytest

from app import app
from models import Booking, Seat, Trip, Vehicle, db


@pytest.fixture
def client():
    """Configure an isolated in-memory database for each test."""
    app.config.update(
        TESTING=True,
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
    )

    with app.app_context():
        db.create_all()

        vehicle = Vehicle(
            name="Executive Bus",
            type="bus",
            total_seats=3,
            left_columns=2,
            right_columns=2,
        )
        db.session.add(vehicle)
        db.session.flush()

        seats = [
            Seat(vehicle_id=vehicle.id, number="AUX", seat_type="driver_side", row=0, column=5),
            Seat(vehicle_id=vehicle.id, number="01", seat_type="standard", row=1, column=1),
            Seat(vehicle_id=vehicle.id, number="02", seat_type="standard", row=1, column=2),
        ]
        db.session.add_all(seats)
        db.session.flush()

        trip = Trip(
            vehicle_id=vehicle.id,
            description="Test Trip",
            trip_date=date.today(),
            is_active=True,
        )
        db.session.add(trip)
        db.session.commit()

        with app.test_client() as test_client:
            yield test_client, trip.id, {s.number: s.id for s in seats}

        db.session.remove()
        db.drop_all()


def test_duplicate_booking_returns_409_conflict(client):
    """Two operators booking the same seat must result in 201 Created and 409 Conflict."""
    test_client, trip_id, seat_ids = client

    first_res = test_client.post(
        "/api/bookings",
        json={
            "trip_id": trip_id,
            "seat_id": seat_ids["01"],
            "passenger_name": "Maria Silva",
            "status": "occupied",
        },
    )
    assert first_res.status_code == 201

    second_res = test_client.post(
        "/api/bookings",
        json={
            "trip_id": trip_id,
            "seat_id": seat_ids["01"],
            "passenger_name": "João Souza",
            "status": "occupied",
        },
    )
    assert second_res.status_code == 409
    assert "error" in second_res.get_json()

    # Original booking must remain intact
    with app.app_context():
        booking = Booking.query.filter_by(trip_id=trip_id, seat_id=seat_ids["01"]).one()
        assert booking.passenger_name == "Maria Silva"


def test_block_seat_without_passenger_name(client):
    """Blocking a seat for maintenance must succeed without a passenger name."""
    test_client, trip_id, seat_ids = client

    res = test_client.post(
        "/api/bookings",
        json={
            "trip_id": trip_id,
            "seat_id": seat_ids["AUX"],
            "status": "blocked",
            "notes": "Cinto de segurança em manutenção",
        },
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["status"] == "blocked"
    assert data["passenger_name"] is None


def test_occupied_seat_requires_passenger_name(client):
    """Occupying a seat without a passenger name must be rejected with 400 Bad Request."""
    test_client, trip_id, seat_ids = client

    res = test_client.post(
        "/api/bookings",
        json={
            "trip_id": trip_id,
            "seat_id": seat_ids["01"],
            "status": "occupied",
            "passenger_name": "   ",
        },
    )
    assert res.status_code == 400


def test_atomic_seat_move_success_and_conflict(client):
    """
    Moving a passenger to a free seat succeeds; moving to an already occupied seat
    returns 409 Conflict and preserves the passenger's original seat.
    """
    test_client, trip_id, seat_ids = client

    # Book seat 01 for Maria and seat 02 for João
    maria_res = test_client.post(
        "/api/bookings",
        json={
            "trip_id": trip_id,
            "seat_id": seat_ids["01"],
            "passenger_name": "Maria Silva",
            "status": "occupied",
        },
    )
    joao_res = test_client.post(
        "/api/bookings",
        json={
            "trip_id": trip_id,
            "seat_id": seat_ids["02"],
            "passenger_name": "João Souza",
            "status": "occupied",
        },
    )
    assert maria_res.status_code == 201
    assert joao_res.status_code == 201

    maria_booking_id = maria_res.get_json()["id"]

    # 1. Conflict: try moving Maria from seat 01 to seat 02 (occupied by João)
    conflict_res = test_client.patch(
        f"/api/bookings/{maria_booking_id}/move",
        json={"target_seat_id": seat_ids["02"]},
    )
    assert conflict_res.status_code == 409

    # Maria must still be on seat 01 (transaction rolled back cleanly)
    with app.app_context():
        maria_booking = db.session.get(Booking, maria_booking_id)
        assert maria_booking.seat_id == seat_ids["01"]

    # 2. Success: move Maria from seat 01 to free driver-side seat AUX
    success_res = test_client.patch(
        f"/api/bookings/{maria_booking_id}/move",
        json={"target_seat_id": seat_ids["AUX"]},
    )
    assert success_res.status_code == 200
    assert success_res.get_json()["seat_id"] == seat_ids["AUX"]