import logging
import os
import socket
import time
from contextlib import contextmanager

import psycopg2
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from psycopg2.extras import RealDictCursor

load_dotenv()

app = Flask(__name__)

APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
APP_ENV = os.getenv("APP_ENV", "development")
HOSTNAME = socket.gethostname()

VALID_STATUSES = {
    "available",
    "in_use",
    "maintenance",
    "retired",
}

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger("inventory")


# Database connection

@contextmanager
def get_db():
    connection = psycopg2.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "inventory"),
        user=os.getenv("DB_USER", "inventory_app"),
        password=os.getenv("DB_PASSWORD", ""),
        connect_timeout=3,
        cursor_factory=RealDictCursor,
    )

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# Request logging

@app.before_request
def before_request():
    request.start_time = time.monotonic()


@app.after_request
def after_request(response):
    duration = (
        time.monotonic() - request.start_time
    ) * 1000

    logger.info(
        "method=%s path=%s status=%s duration_ms=%.2f",
        request.method,
        request.path,
        response.status_code,
        duration,
    )

    response.headers["X-App-Version"] = APP_VERSION
    response.headers["X-Backend-Host"] = HOSTNAME

    return response


# Error handlers

@app.errorhandler(psycopg2.Error)
def database_error(error):
    logger.error(
        "Database error: %s",
        type(error).__name__,
    )

    return jsonify({
        "error": "Database operation failed"
    }), 503


@app.errorhandler(psycopg2.errors.UniqueViolation)
def unique_error(error):
    return jsonify({
        "error": "Serial number already exists"
    }), 409


# Service endpoints

@app.get("/")
def index():
    return jsonify({
        "service": "Inventory API",
        "version": APP_VERSION,
        "hostname": HOSTNAME,
        "environment": APP_ENV,
    })


@app.get("/health")
def health():
    if os.getenv(
        "FAIL_HEALTHCHECK", "false"
    ).lower() == "true":
        return jsonify({
            "status": "unhealthy"
        }), 500

    return jsonify({
        "status": "healthy",
        "hostname": HOSTNAME,
    })


@app.get("/ready")
def readiness():
    try:
        with get_db() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.execute(
                    "SELECT id FROM equipment LIMIT 1"
                )

        return jsonify({
            "status": "ready",
            "database": "connected",
        })

    except psycopg2.Error:
        return jsonify({
            "status": "not ready",
            "database": "unavailable",
        }), 503


@app.get("/version")
def version():
    return jsonify({
        "version": APP_VERSION,
        "environment": APP_ENV,
        "hostname": HOSTNAME,
    })


# Validation

def validate_equipment(data):
    if not isinstance(data, dict):
        return "JSON object is required"

    required_fields = {
        "name": 255,
        "category": 100,
        "serial_number": 100,
        "location": 255,
    }

    for field, max_length in required_fields.items():
        value = data.get(field)

        if not isinstance(value, str) or not value.strip():
            return f"Field '{field}' is required"

        if len(value) > max_length:
            return f"Field '{field}' is too long"

    status = data.get("status", "available")

    if not isinstance(status, str):
        return "Invalid equipment status"

    if status not in VALID_STATUSES:
        return "Invalid equipment status"

    if not isinstance(data.get("description", ""), str):
        return "Description must be a string"

    return None


# Get all equipment

@app.get("/equipment")
def get_equipment():
    status = request.args.get("status")
    category = request.args.get("category")
    search = request.args.get("search")

    query = "SELECT * FROM equipment WHERE 1=1"
    params = []

    if status:
        query += " AND status = %s"
        params.append(status)

    if category:
        query += " AND category = %s"
        params.append(category)

    if search:
        query += """
            AND (
                name ILIKE %s
                OR serial_number ILIKE %s
                OR location ILIKE %s
            )
        """

        params.extend([f"%{search}%"] * 3)

    query += " ORDER BY id DESC"

    with get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params)
            equipment = cursor.fetchall()

    return jsonify(equipment)


# Get equipment by ID

@app.get("/equipment/<int:equipment_id>")
def get_equipment_by_id(equipment_id):
    with get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM equipment WHERE id = %s",
                (equipment_id,),
            )

            equipment = cursor.fetchone()

    if not equipment:
        return jsonify({
            "error": "Equipment not found"
        }), 404

    return jsonify(equipment)


# Create equipment

@app.post("/equipment")
def create_equipment():
    data = request.get_json(silent=True)

    error = validate_equipment(data)

    if error:
        return jsonify({"error": error}), 400

    with get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO equipment (
                    name,
                    category,
                    serial_number,
                    location,
                    status,
                    description
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    data["name"].strip(),
                    data["category"].strip(),
                    data["serial_number"].strip(),
                    data["location"].strip(),
                    data.get("status", "available"),
                    data.get("description", ""),
                ),
            )

            equipment = cursor.fetchone()

    logger.info(
        "Equipment created id=%s",
        equipment["id"],
    )

    return jsonify(equipment), 201


# Update equipment

@app.put("/equipment/<int:equipment_id>")
def update_equipment(equipment_id):
    data = request.get_json(silent=True)

    error = validate_equipment(data)

    if error:
        return jsonify({"error": error}), 400

    with get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE equipment
                SET
                    name = %s,
                    category = %s,
                    serial_number = %s,
                    location = %s,
                    status = %s,
                    description = %s,
                    updated_at = NOW()
                WHERE id = %s
                RETURNING *
                """,
                (
                    data["name"].strip(),
                    data["category"].strip(),
                    data["serial_number"].strip(),
                    data["location"].strip(),
                    data.get("status", "available"),
                    data.get("description", ""),
                    equipment_id,
                ),
            )

            equipment = cursor.fetchone()

    if not equipment:
        return jsonify({
            "error": "Equipment not found"
        }), 404

    logger.info(
        "Equipment updated id=%s",
        equipment_id,
    )

    return jsonify(equipment)


# Change equipment status

@app.patch("/equipment/<int:equipment_id>/status")
def update_status(equipment_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "JSON object is required"
        }), 400

    status = data.get("status")

    if not isinstance(status, str) or status not in VALID_STATUSES:
        return jsonify({
            "error": "Invalid equipment status"
        }), 400

    with get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE equipment
                SET status = %s, updated_at = NOW()
                WHERE id = %s
                RETURNING *
                """,
                (status, equipment_id),
            )

            equipment = cursor.fetchone()

    if not equipment:
        return jsonify({
            "error": "Equipment not found"
        }), 404

    logger.info(
        "Equipment status changed id=%s status=%s",
        equipment_id,
        status,
    )

    return jsonify(equipment)


# Delete equipment

@app.delete("/equipment/<int:equipment_id>")
def delete_equipment(equipment_id):
    with get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                DELETE FROM equipment
                WHERE id = %s
                RETURNING id
                """,
                (equipment_id,),
            )

            equipment = cursor.fetchone()

    if not equipment:
        return jsonify({
            "error": "Equipment not found"
        }), 404

    logger.info(
        "Equipment deleted id=%s",
        equipment_id,
    )

    return "", 204


# Statistics

@app.get("/stats")
def get_stats():
    with get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT status, COUNT(*) AS count
                FROM equipment
                GROUP BY status
                """
            )

            rows = cursor.fetchall()

    stats = {
        status: 0
        for status in VALID_STATUSES
    }

    for row in rows:
        stats[row["status"]] = row["count"]

    stats["total"] = sum(stats.values())

    return jsonify(stats)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("APP_PORT", "8000")),
    )