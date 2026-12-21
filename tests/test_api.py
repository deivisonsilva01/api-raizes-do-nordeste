from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pytest

from app.main import app
from app.database import Base, get_db
from app.models import User, Unit, Product, UnitStock
from app.security import hash_password

@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    db.add_all([
        User(nome="Cliente Teste", email="cliente@example.com", senha_hash=hash_password("Cliente123!"), perfil="CLIENTE", consentimento_fidelidade=True),
        User(nome="Cozinha Teste", email="cozinha@example.com", senha_hash=hash_password("Cozinha123!"), perfil="COZINHA"),
        User(nome="Admin Teste", email="admin@example.com", senha_hash=hash_password("Admin123!"), perfil="ADMIN"),
        Unit(id=1, nome="Unidade Teste", endereco="Rua Teste, 1", cidade="Recife/PE", ativa=True),
        Product(id=1, nome="Baião de Dois", descricao="Prato regional", categoria="Prato", preco=20.0, ativo=True),
        Product(id=2, nome="Tapioca", descricao="Lanche", categoria="Lanche", preco=10.0, ativo=True),
        UnitStock(unidade_id=1, produto_id=1, quantidade=10, quantidade_minima=1),
        UnitStock(unidade_id=1, produto_id=2, quantidade=3, quantidade_minima=1),
    ])
    db.commit(); db.close()
    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

def token(client, email, senha):
    response = client.post("/auth/login", json={"email": email, "senha": senha})
    assert response.status_code == 200
    return response.json()["accessToken"]

def test_fluxo_pedido_pagamento_e_fidelidade(client):
    client_token = token(client, "cliente@example.com", "Cliente123!")
    headers = {"Authorization": f"Bearer {client_token}"}
    created = client.post("/pedidos", headers=headers, json={
        "unidadeId": 1, "canalPedido": "APP", "itens": [{"produtoId": 1, "quantidade": 2}], "idempotencyKey": "teste-001"
    })
    assert created.status_code == 201
    order_id = created.json()["pedidoId"]
    payment = client.post("/pagamentos/mock", headers=headers, json={"pedidoId": order_id, "resultadoDesejado": "APROVADO"})
    assert payment.status_code == 200
    assert payment.json()["statusPedido"] == "EM_PREPARO"
    kitchen_token = token(client, "cozinha@example.com", "Cozinha123!")
    kitchen_headers = {"Authorization": f"Bearer {kitchen_token}"}
    ready = client.patch(f"/pedidos/{order_id}/status", headers=kitchen_headers, json={"status": "PRONTO"})
    assert ready.status_code == 200
    delivered = client.patch(f"/pedidos/{order_id}/status", headers=kitchen_headers, json={"status": "ENTREGUE"})
    assert delivered.status_code == 200
    balance = client.get("/fidelidade/saldo", headers=headers)
    assert balance.status_code == 200
    assert balance.json()["saldoPontos"] == 4

def test_estoque_insuficiente_e_canal_obrigatorio(client):
    client_token = token(client, "cliente@example.com", "Cliente123!")
    headers = {"Authorization": f"Bearer {client_token}"}
    missing_channel = client.post("/pedidos", headers=headers, json={
        "unidadeId": 1, "itens": [{"produtoId": 1, "quantidade": 1}]
    })
    assert missing_channel.status_code == 422
    no_stock = client.post("/pedidos", headers=headers, json={
        "unidadeId": 1, "canalPedido": "TOTEM", "itens": [{"produtoId": 2, "quantidade": 20}]
    })
    assert no_stock.status_code == 409
    assert no_stock.json()["error"] == "ESTOQUE_INSUFICIENTE"

def test_pagamento_recusado_devolve_estoque(client):
    client_token = token(client, "cliente@example.com", "Cliente123!")
    headers = {"Authorization": f"Bearer {client_token}"}
    created = client.post("/pedidos", headers=headers, json={
        "unidadeId": 1, "canalPedido": "WEB", "itens": [{"produtoId": 1, "quantidade": 1}]
    })
    assert created.status_code == 201
    payment = client.post("/pagamentos/mock", headers=headers, json={"pedidoId": created.json()["pedidoId"], "resultadoDesejado": "RECUSADO"})
    assert payment.status_code == 200
    assert payment.json()["statusPedido"] == "CANCELADO"

def test_cliente_nao_pode_movimentar_estoque(client):
    client_token = token(client, "cliente@example.com", "Cliente123!")
    response = client.post("/estoque/unidades/1/movimentacoes", headers={"Authorization": f"Bearer {client_token}"},
                           json={"produtoId": 1, "tipo": "ENTRADA", "quantidade": 5})
    assert response.status_code == 403
