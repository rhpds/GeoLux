"""Tests for production Kafka client configuration."""

from __future__ import annotations

import pytest

from events.kafka_config import build_kafka_config


def test_plaintext_local_config(monkeypatch):
    monkeypatch.setenv("GEOLUX_KAFKA_BROKERS", "localhost:9092")
    monkeypatch.setenv("GEOLUX_KAFKA_SECURITY_PROTOCOL", "PLAINTEXT")
    config = build_kafka_config()
    assert config["bootstrap.servers"] == "localhost:9092"
    assert config["security.protocol"] == "PLAINTEXT"
    assert "sasl.password" not in config


def test_sasl_ssl_config(monkeypatch):
    monkeypatch.setenv("GEOLUX_KAFKA_SECURITY_PROTOCOL", "SASL_SSL")
    monkeypatch.setenv("GEOLUX_KAFKA_SASL_USERNAME", "geolux")
    monkeypatch.setenv("GEOLUX_KAFKA_SASL_PASSWORD", "secret")
    monkeypatch.setenv("GEOLUX_KAFKA_SSL_CA_LOCATION", "/var/run/secrets/kafka/ca.crt")
    config = build_kafka_config()
    assert config["security.protocol"] == "SASL_SSL"
    assert config["sasl.username"] == "geolux"
    assert config["ssl.ca.location"].endswith("ca.crt")


def test_sasl_requires_credentials(monkeypatch):
    monkeypatch.setenv("GEOLUX_KAFKA_SECURITY_PROTOCOL", "SASL_SSL")
    monkeypatch.delenv("GEOLUX_KAFKA_SASL_USERNAME", raising=False)
    monkeypatch.delenv("GEOLUX_KAFKA_SASL_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="username and password"):
        build_kafka_config()


def test_rejects_unknown_protocol(monkeypatch):
    monkeypatch.setenv("GEOLUX_KAFKA_SECURITY_PROTOCOL", "INSECURE")
    with pytest.raises(ValueError, match="Unsupported"):
        build_kafka_config()
