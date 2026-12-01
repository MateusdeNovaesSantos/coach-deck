from datetime import date
from flask import Flask, jsonify, render_template, request
from sqlalchemy.exc import IntegrityError

from config import Config
from models import Booking, Seat, Trip, Vehicle, db

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)


# ---------------------------------------------------------------------------
# Web Views (HTML / Jinja2)
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Vehicle and trip selection screen."""
    selected_date_str = request.args.get("date")
    try:
        selected_date = date.fromisoformat(selected_date_str) if selected_date_str else date.today()
    except ValueError:
        selected_date = date.today()

    vehicles = Vehicle.query.order_by(Vehicle.id).all()
    all_trips = Trip.query.order_by(Trip.trip_date.desc(), Trip.id.desc()).all()

    vehicle_cards = []
    for vehicle in vehicles:
        # Pick the most recent active trip for the selected date, or fallback to latest active trip
        trip = (
            Trip.query.filter_by(vehicle_id=vehicle.id, trip_date=selected_date, is_active=True)
            .order_by(Trip.id.desc())
            .first()
        )
        if not trip:
            trip = (
                Trip.query.filter_by(vehicle_id=vehicle.id, is_active=True)
                .order_by(Trip.trip_date.desc(), Trip.id.desc())
                .first()
            )

        occupied_count = 0
        blocked_count = 0
        if trip:
            occupied_count = Booking.query.filter_by(trip_id=trip.id, status="occupied").count()
            blocked_count = Booking.query.filter_by(trip_id=trip.id, status="blocked").count()

        available_count = max(vehicle.total_seats - occupied_count - blocked_count, 0)

        vehicle_cards.append(
            {
                "vehicle": vehicle,
                "trip": trip,
                "occupied": occupied_count,
                "blocked": blocked_count,
                "available": available_count,
            }
        )

    return render_template(
        "index.html",
        vehicle_cards=vehicle_cards,
        all_trips=all_trips,
        selected_date=selected_date.isoformat(),
    )


@app.route("/trips/<int:trip_id>")
def seat_map(trip_id: int):
    """Interactive seat map for a specific trip."""
    trip = db.get_or_404(Trip, trip_id)
    vehicle = trip.vehicle

    seats = (
        Seat.query.filter_by(vehicle_id=vehicle.id)
        .order_by(Seat.row, Seat.column)
        .all()
    )
    bookings = Booking.query.filter_by(trip_id=trip.id).all()
    bookings_by_seat = {b.seat_id: b for b in bookings}

    occupied_count = sum(1 for b in bookings if b.status == "occupied")
    blocked_count = sum(1 for b in bookings if b.status == "blocked")
    available_count = max(vehicle.total_seats - occupied_count - blocked_count, 0)

    # Total CSS Grid columns = left + 1 aisle + right
    grid_columns = vehicle.left_columns + 1 + vehicle.right_columns

    return render_template(
        "seat_map.html",
        trip=trip,
        vehicle=vehicle,
        seats=seats,
        bookings_by_seat=bookings_by_seat,
        grid_columns=grid_columns,
        summary={
            "occupied": occupied_count,
            "blocked": blocked_count,
            "available": available_count,
        },
    )


# ---------------------------------------------------------------------------
# API: Trips
# ---------------------------------------------------------------------------

@app.route("/api/trips", methods=["GET"])
def list_trips():
    """List trips with optional filtering by vehicle_id and trip_date."""
    query = Trip.query

    vehicle_id = request.args.get("vehicle_id", type=int)
    trip_date_str = request.args.get("date")

    if vehicle_id:
        query = query.filter_by(vehicle_id=vehicle_id)
    if trip_date_str:
        try:
            query = query.filter_by(trip_date=date.fromisoformat(trip_date_str))
        except ValueError:
            return jsonify({"error": "Formato de data inválido. Use AAAA-MM-DD."}), 400

    trips = query.order_by(Trip.trip_date.desc(), Trip.id.desc()).all()
    return jsonify(
        [
            {
                "id": t.id,
                "vehicle_id": t.vehicle_id,
                "vehicle_name": t.vehicle.name,
                "description": t.description,
                "trip_date": t.trip_date.isoformat(),
                "is_active": t.is_active,
            }
            for t in trips
        ]
    )


@app.route("/api/trips", methods=["POST"])
def create_trip():
    """Create a new trip/shift for a vehicle."""
    data = request.get_json(silent=True) or {}

    vehicle_id = data.get("vehicle_id")
    description = (data.get("description") or "").strip()
    trip_date_str = data.get("trip_date")

    if not vehicle_id or not description:
        return jsonify({"error": "Veículo e descrição da viagem são obrigatórios."}), 400

    vehicle = db.session.get(Vehicle, vehicle_id)
    if not vehicle:
        return jsonify({"error": "Veículo não encontrado."}), 404

    try:
        trip_date = date.fromisoformat(trip_date_str) if trip_date_str else date.today()
    except ValueError:
        return jsonify({"error": "Data da viagem inválida. Use AAAA-MM-DD."}), 400

    trip = Trip(
        vehicle_id=vehicle.id,
        description=description,
        trip_date=trip_date,
        is_active=True,
    )
    db.session.add(trip)
    db.session.commit()

    return (
        jsonify(
            {
                "id": trip.id,
                "vehicle_id": trip.vehicle_id,
                "description": trip.description,
                "trip_date": trip.trip_date.isoformat(),
                "is_active": trip.is_active,
            }
        ),
        201,
    )


@app.route("/api/trips/<int:trip_id>/status", methods=["GET"])
def trip_status(trip_id: int):
    """Lightweight endpoint for frontend polling to sync all workstations."""
    trip = db.get_or_404(Trip, trip_id)
    bookings = Booking.query.filter_by(trip_id=trip.id).all()

    occupied = sum(1 for b in bookings if b.status == "occupied")
    blocked = sum(1 for b in bookings if b.status == "blocked")
    available = max(trip.vehicle.total_seats - occupied - blocked, 0)

    return jsonify(
        {
            "trip_id": trip.id,
            "summary": {
                "occupied": occupied,
                "blocked": blocked,
                "available": available,
            },
            "bookings": [b.to_dict() for b in bookings],
        }
    )


# ---------------------------------------------------------------------------
# API: Bookings (Create, Update, Atomic Move, Delete)
# ---------------------------------------------------------------------------

@app.route("/api/bookings", methods=["POST"])
def save_booking():
    """
    Create or update a seat booking.
    Returns HTTP 409 Conflict if another operator booked the same seat simultaneously.
    """
    data = request.get_json(silent=True) or {}

    booking_id = data.get("booking_id")
    trip_id = data.get("trip_id")
    seat_id = data.get("seat_id")
    status = data.get("status", "occupied")
    passenger_name = (data.get("passenger_name") or "").strip() or None
    passenger_contact = (data.get("passenger_contact") or "").strip() or None
    notes = (data.get("notes") or "").strip() or None

    if status not in ("occupied", "blocked"):
        return jsonify({"error": "Status inválido. Use 'occupied' ou 'blocked'."}), 400

    if status == "occupied" and not passenger_name:
        return jsonify({"error": "O nome do passageiro é obrigatório para ocupar o assento."}), 400

    # Update existing booking
    if booking_id:
        booking = db.session.get(Booking, booking_id)
        if not booking:
            return jsonify({"error": "Reserva não encontrada."}), 404

        booking.status = status
        booking.passenger_name = passenger_name if status == "occupied" else None
        booking.passenger_contact = passenger_contact if status == "occupied" else None
        booking.notes = notes

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({"error": "Erro de integridade ao atualizar a reserva."}), 409

        return jsonify(booking.to_dict()), 200

    # Create new booking
    if not trip_id or not seat_id:
        return jsonify({"error": "Viagem e assento são obrigatórios."}), 400

    trip = db.session.get(Trip, trip_id)
    seat = db.session.get(Seat, seat_id)
    if not trip or not seat or seat.vehicle_id != trip.vehicle_id:
        return jsonify({"error": "Viagem ou assento inválido para este veículo."}), 400

    booking = Booking(
        trip_id=trip.id,
        seat_id=seat.id,
        status=status,
        passenger_name=passenger_name if status == "occupied" else None,
        passenger_contact=passenger_contact if status == "occupied" else None,
        notes=notes,
    )
    db.session.add(booking)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return (
            jsonify(
                {
                    "error": "Este assento acabou de ser reservado por outro operador. O mapa será atualizado."
                }
            ),
            409,
        )

    return jsonify(booking.to_dict()), 201


@app.route("/api/bookings/<int:booking_id>/move", methods=["PATCH"])
def move_booking(booking_id: int):
    """
    Atomically move an existing booking to another free seat in the same vehicle.
    Protected by PostgreSQL UNIQUE(trip_id, seat_id) constraint.
    """
    data = request.get_json(silent=True) or {}
    target_seat_id = data.get("target_seat_id")

    if not target_seat_id:
        return jsonify({"error": "Informe o assento de destino."}), 400

    booking = db.session.get(Booking, booking_id)
    if not booking:
        return jsonify({"error": "Reserva não encontrada."}), 404

    target_seat = db.session.get(Seat, target_seat_id)
    if not target_seat or target_seat.vehicle_id != booking.trip.vehicle_id:
        return jsonify({"error": "Assento de destino inválido para este veículo."}), 400

    if booking.seat_id == target_seat.id:
        return jsonify(booking.to_dict()), 200

    booking.seat_id = target_seat.id

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return (
            jsonify(
                {
                    "error": "O assento de destino já está ocupado ou bloqueado. Escolha outro assento."
                }
            ),
            409,
        )

    return jsonify(booking.to_dict()), 200


@app.route("/api/bookings/<int:booking_id>", methods=["DELETE"])
def delete_booking(booking_id: int):
    """Release a seat by deleting its booking."""
    booking = db.session.get(Booking, booking_id)
    if not booking:
        return jsonify({"error": "Reserva não encontrada."}), 404

    db.session.delete(booking)
    db.session.commit()

    return jsonify({"message": "Assento liberado com sucesso."}), 200


if __name__ == "__main__":
    app.run(debug=True)