from unittest.mock import Mock

from app import create_app, services


def test_lazy_providers_and_owned_connection(monkeypatch):
    client, db = Mock(), object()
    connect = Mock(return_value=(client, db))
    ai = Mock()
    monkeypatch.setattr(services, 'connect_database', connect)
    monkeypatch.setattr(services, 'AIService', ai)
    providers = services.Services()
    connect.assert_not_called()
    assert providers.database() is providers.database() is db
    connect.assert_called_once()
    ai.assert_not_called()
    assert providers.ai() is providers.ai()
    ai.assert_called_once()
    providers.close()
    providers.close()
    client.close.assert_called_once()


def test_flask_injected_dependencies_remain_caller_owned(monkeypatch):
    db, ai = Mock(), object()
    monkeypatch.setattr(services, 'connect_database', Mock(side_effect=AssertionError))
    monkeypatch.setattr(services, 'AIService', Mock(side_effect=AssertionError))
    app = create_app({'TESTING': True}, database=db, ai=ai)
    providers = app.extensions['services']
    assert providers.database() is db
    assert providers.ai() is ai
    providers.close()
    db.client.close.assert_not_called()
