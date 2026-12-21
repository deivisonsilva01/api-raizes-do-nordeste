# API - Rede Raízes do Nordeste

Projeto acadêmico demonstrativo para a trilha Back-End. A API utiliza FastAPI, SQLAlchemy, SQLite e JWT HS256. O serviço de pagamento é **simulado**: não recebe nem processa dinheiro real.

## Requisitos
- Python 3.11 ou superior
- pip
- (Opcional) Postman para executar a coleção `postman/Raizes_do_Nordeste.postman_collection.json`

## Instalação e execução

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env  # Windows: copy .env.example .env
```

Edite `.env` e substitua `JWT_SECRET` por um segredo aleatório forte. Em seguida:

```bash
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

- API: http://127.0.0.1:8000
- Swagger/OpenAPI: http://127.0.0.1:8000/docs
- OpenAPI JSON: http://127.0.0.1:8000/openapi.json
- Saúde: http://127.0.0.1:8000/health

## Usuários de demonstração
Os valores abaixo são apenas para ambiente local de estudo. Altere-os antes de qualquer publicação.

| Perfil | E-mail | Senha inicial |
|---|---|---|
| ADMIN | admin@raizes.com.br | Admin123! |
| CLIENTE | cliente@raizes.com.br | Cliente123! |
| COZINHA | cozinha@raizes.com.br | Cozinha123! |
| GERENTE | gerente@raizes.com.br | Gerente123! |

O `seed` cria uma unidade fictícia em Recife/PE, três produtos regionais e o estoque inicial.

## Fluxo principal (pedido → pagamento mock → status)
1. Faça login em `POST /auth/login` com o cliente.
2. Crie o pedido em `POST /pedidos`. O campo `canalPedido` é obrigatório e aceita `APP`, `TOTEM`, `BALCAO`, `PICKUP` ou `WEB`.
3. Solicite a simulação em `POST /pagamentos/mock`, com `resultadoDesejado` igual a `APROVADO` ou `RECUSADO`.
4. Com o perfil COZINHA, altere o pedido para `PRONTO` e depois `ENTREGUE` em `PATCH /pedidos/{id}/status`.
5. Se houver consentimento de fidelidade, a entrega credita pontos ao cliente.

O estoque é reservado ao criar o pedido. Se o pagamento for recusado ou o pedido for cancelado dentro das regras, o estoque reservado é devolvido.

## Endpoints principais

| Método | Rota | Acesso | Finalidade |
|---|---|---|---|
| POST | `/auth/register` | Público | Cadastro de cliente |
| POST | `/auth/login` | Público | Emissão de JWT |
| GET | `/auth/me` | JWT | Perfil do usuário autenticado |
| GET | `/unidades` | Público | Listar unidades |
| GET | `/unidades/{unit_id}/cardapio` | Público | Cardápio e disponibilidade da unidade |
| GET | `/produtos` | Público | Produtos paginados |
| POST | `/produtos` | ADMIN/GERENTE | Cadastrar produto |
| GET | `/estoque/unidades/{unit_id}` | ADMIN/GERENTE/ATENDENTE/COZINHA | Consultar estoque |
| POST | `/estoque/unidades/{unit_id}/movimentacoes` | ADMIN/GERENTE | Entrada ou saída de estoque |
| POST | `/pedidos` | CLIENTE | Criar pedido; exige `canalPedido` |
| GET | `/pedidos` | JWT | Consultar e filtrar por `canalPedido` e `status` |
| GET | `/pedidos/{order_id}` | JWT | Consultar pedido |
| POST | `/pagamentos/mock` | CLIENTE/ATENDENTE/GERENTE/ADMIN | Registrar resultado simulado |
| GET | `/pagamentos/{payment_id}` | JWT | Consultar pagamento |
| PATCH | `/pedidos/{order_id}/status` | COZINHA/GERENTE/ADMIN | Atualizar preparo/entrega |
| POST | `/pedidos/{order_id}/cancelamento` | CLIENTE/GERENTE/ADMIN | Cancelar pedido elegível |
| GET | `/fidelidade/saldo` | JWT + consentimento | Consultar pontos |
| GET | `/fidelidade/historico` | JWT | Histórico de pontos |
| POST | `/fidelidade/resgates` | JWT + consentimento | Resgatar em blocos de 100 pontos |
| GET | `/auditoria` | ADMIN/GERENTE | Consultar trilha de auditoria |

## Padrão de erros
As falhas usam JSON padronizado, por exemplo:

```json
{
  "error": "ESTOQUE_INSUFICIENTE",
  "message": "Não há quantidade suficiente para um ou mais itens.",
  "details": [{"field": "itens.produtoId.1", "issue": "Solicitado: 500; disponível: 50"}],
  "timestamp": "2026-11-25T15:00:00+00:00",
  "path": "/pedidos",
  "requestId": "identificador-da-requisicao"
}
```

## Testes

```bash
python -m pytest -q
```

A coleção Postman está em `postman/Raizes_do_Nordeste.postman_collection.json`. Importe-a, defina `baseUrl` como `http://127.0.0.1:8000` e execute as pastas em ordem. Os scripts de teste salvam tokens e o identificador do pedido no ambiente.

## Estrutura

```text
app/                API, schemas, domínio, segurança e persistência
alembic/            migração inicial do banco
postman/            coleção com cenários positivos e negativos
tests/              testes automatizados básicos
diagrams/           diagramas-fonte em DOT
```

## Limitações e próximos passos
- O pagamento é exclusivamente mock e não se conecta a adquirente.
- Promoções/campanhas estão descritas no relatório acadêmico como regra proposta; não há motor promocional implementado.
- O banco padrão é SQLite para facilitar execução local. Em produção, recomenda-se PostgreSQL, HTTPS, gestão de segredos, rate limiting, backups, monitoramento e revisão de segurança.
- O repositório remoto, o histórico de commits e a URL pública do Swagger dependem da publicação pelo aluno. Nenhum link público é alegado neste pacote.
