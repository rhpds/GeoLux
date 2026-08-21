"""Shared, validated Confluent Kafka client configuration."""

from __future__ import annotations

import os


_VALID_PROTOCOLS = {"PLAINTEXT", "SSL", "SASL_PLAINTEXT", "SASL_SSL"}


def build_kafka_config() -> dict:
    """Build common producer/consumer settings from GeoLux environment values."""
    brokers = os.environ.get("GEOLUX_KAFKA_BROKERS", "")
    protocol = os.environ.get("GEOLUX_KAFKA_SECURITY_PROTOCOL", "PLAINTEXT").upper()
    if protocol not in _VALID_PROTOCOLS:
        raise ValueError(f"Unsupported Kafka security protocol: {protocol}")

    config = {
        "bootstrap.servers": brokers,
        "security.protocol": protocol,
        "client.id": os.environ.get("GEOLUX_KAFKA_CLIENT_ID", "geolux"),
    }

    ca_location = os.environ.get("GEOLUX_KAFKA_SSL_CA_LOCATION", "")
    if ca_location:
        config["ssl.ca.location"] = ca_location

    if protocol.startswith("SASL"):
        username = os.environ.get("GEOLUX_KAFKA_SASL_USERNAME", "")
        password = os.environ.get("GEOLUX_KAFKA_SASL_PASSWORD", "")
        if not username or not password:
            raise ValueError("Kafka SASL username and password are required")
        config.update({
            "sasl.mechanism": os.environ.get("GEOLUX_KAFKA_SASL_MECHANISM", "PLAIN"),
            "sasl.username": username,
            "sasl.password": password,
        })

    return config
