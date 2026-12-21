from datetime import datetime, timezone
from uuid import uuid4
from fastapi import FastAPI, Depends, HTTPException, Request, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from app.config import APP_NAME
from app.database import get_db
from app.models import User, Unit, Product, UnitStock, Order, OrderItem, Payment, LoyaltyLedger, AuditLog
from app.schemas import RegisterIn, LoginIn, ProductCreate, OrderCreate, PaymentMockIn, UpdateOrderStatusIn, StockMovementIn, RedeemIn
from app.security import hash_password, verify_password, create_access_token, current_user, require_roles, JWT_EXPIRES_MINUTES

app = FastAPI(title=APP_NAME, version="1.0.0", description="API demonstrativa para a rede fictícia Raízes do Nordeste.")

@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"error": "ERRO_HTTP", "message": str(exc.detail)}
    body = {"error": detail.get("error", "ERRO_HTTP"), "message": detail.get("message", "Ocorreu um erro."),
            "details": detail.get("details", []), "timestamp": datetime.now(timezone.utc).isoformat(),
            "path": request.url.path, "requestId": request.headers.get("X-Request-ID", str(uuid4()))}
    return JSONResponse(status_code=exc.status_code, content=body)

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    details = [{"field": ".".join(str(x) for x in e["loc"] if x != "body"), "issue": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"error": "DADOS_INVALIDOS", "message": "Revise os campos enviados.",
        "details": details, "timestamp": datetime.now(timezone.utc).isoformat(), "path": request.url.path,
        "requestId": request.headers.get("X-Request-ID", str(uuid4()))})

def log_action(db: Session, actor_id: int | None, action: str, entity: str, entity_id: int | str, metadata: dict | None = None):
    db.add(AuditLog(ator_id=actor_id, acao=action, entidade=entity, entidade_id=str(entity_id), metadados=metadata or {}))

def money(value: float) -> float:
    return round(float(value) + 1e-9, 2)

def order_payload(order: Order):
    return {"pedidoId": order.id, "unidadeId": order.unidade_id, "clienteId": order.usuario_id,
            "canalPedido": order.canal_pedido, "status": order.status, "total": money(order.total),
            "itens": [{"produtoId": i.produto_id, "produto": i.produto.nome, "quantidade": i.quantidade,
                       "precoUnitario": money(i.preco_unitario), "subtotal": money(i.subtotal)} for i in order.itens],
            "criadoEm": order.criado_em.isoformat() if order.criado_em else None}

def find_order(db: Session, order_id: int) -> Order:
    order = db.scalar(select(Order).options(joinedload(Order.itens).joinedload(OrderItem.produto)).where(Order.id == order_id))
    if not order:
        raise HTTPException(404, {"error": "PEDIDO_NAO_ENCONTRADO", "message": "Pedido não encontrado."})
    return order

def ensure_can_view_order(order: Order, user: User):
    if user.perfil == "CLIENTE" and order.usuario_id != user.id:
        raise HTTPException(403, {"error": "PERMISSAO_NEGADA", "message": "Você só pode consultar seus próprios pedidos."})

def restore_order_stock(db: Session, order: Order):
    for item in order.itens:
        stock = db.scalar(select(UnitStock).where(UnitStock.unidade_id == order.unidade_id, UnitStock.produto_id == item.produto_id))
        if stock:
            stock.quantidade += item.quantidade

def apply_payment(db: Session, order: Order, result: str, actor: User):
    if order.status != "AGUARDANDO_PAGAMENTO":
        raise HTTPException(409, {"error": "STATUS_INCOMPATIVEL", "message": "O pedido não está aguardando pagamento."})
    existing = db.scalar(select(Payment).where(Payment.pedido_id == order.id))
    if existing:
        raise HTTPException(409, {"error": "PAGAMENTO_JA_REGISTRADO", "message": "Já existe pagamento registrado para este pedido."})
    payload_in = {"pedidoId": order.id, "resultadoDesejado": result, "provedor": "MOCK"}
    if result == "APROVADO":
        order.status = "EM_PREPARO"
        payment_status = "APROVADO"
        message = "Pagamento simulado aprovado. Pedido encaminhado para preparo."
    else:
        order.status = "CANCELADO"
        payment_status = "RECUSADO"
        restore_order_stock(db, order)
        message = "Pagamento simulado recusado. Pedido cancelado e estoque reservado devolvido."
    response = {"status": payment_status, "mensagem": message, "transacao": f"MOCK-{uuid4().hex[:12].upper()}"}
    payment = Payment(pedido_id=order.id, provedor="MOCK", status=payment_status, valor=order.total,
                      requisicao=payload_in, resposta=response, referencia_externa=response["transacao"])
    db.add(payment)
    log_action(db, actor.id, "PAGAMENTO_MOCK_" + payment_status, "PEDIDO", order.id, {"valor": order.total})
    db.commit()
    db.refresh(order)
    return payment, order

@app.get("/health", tags=["Sistema"])
def health():
    return {"status": "ok", "servico": APP_NAME}

@app.post("/auth/register", status_code=201, tags=["Autenticação"])
def register(data: RegisterIn, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == data.email.lower()))
    if existing:
        raise HTTPException(409, {"error": "EMAIL_JA_CADASTRADO", "message": "Já existe usuário com este e-mail."})
    user = User(nome=data.nome.strip(), email=data.email.lower(), senha_hash=hash_password(data.senha), perfil="CLIENTE",
                consentimento_fidelidade=data.consentimentoFidelidade,
                consentimento_atualizado_em=datetime.now(timezone.utc) if data.consentimentoFidelidade else None)
    db.add(user); db.commit(); db.refresh(user)
    log_action(db, user.id, "USUARIO_CADASTRADO", "USUARIO", user.id, {"perfil": user.perfil})
    db.commit()
    return {"id": user.id, "nome": user.nome, "email": user.email, "perfil": user.perfil,
            "consentimentoFidelidade": user.consentimento_fidelidade}

@app.post("/auth/login", tags=["Autenticação"])
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not user.ativo or not verify_password(data.senha, user.senha_hash):
        raise HTTPException(401, {"error": "CREDENCIAIS_INVALIDAS", "message": "E-mail ou senha inválidos."})
    return {"accessToken": create_access_token(user), "tokenType": "Bearer", "expiresIn": JWT_EXPIRES_MINUTES * 60,
            "user": {"id": user.id, "nome": user.nome, "perfil": user.perfil}}

@app.get("/auth/me", tags=["Autenticação"])
def me(user: User = Depends(current_user)):
    return {"id": user.id, "nome": user.nome, "email": user.email, "perfil": user.perfil,
            "consentimentoFidelidade": user.consentimento_fidelidade}

@app.get("/unidades", tags=["Unidades"])
def list_units(db: Session = Depends(get_db)):
    rows = db.scalars(select(Unit).where(Unit.ativa == True).order_by(Unit.id)).all()
    return [{"id": x.id, "nome": x.nome, "endereco": x.endereco, "cidade": x.cidade} for x in rows]

@app.get("/unidades/{unit_id}/cardapio", tags=["Unidades", "Produtos"])
def menu_by_unit(unit_id: int, db: Session = Depends(get_db)):
    unit = db.get(Unit, unit_id)
    if not unit or not unit.ativa:
        raise HTTPException(404, {"error": "UNIDADE_NAO_ENCONTRADA", "message": "Unidade não encontrada ou inativa."})
    rows = db.scalars(select(UnitStock).options(joinedload(UnitStock.produto)).where(UnitStock.unidade_id == unit_id)).all()
    return {"unidadeId": unit_id, "unidade": unit.nome, "produtos": [
        {"produtoId": s.produto_id, "nome": s.produto.nome, "descricao": s.produto.descricao,
         "categoria": s.produto.categoria, "preco": money(s.produto.preco), "disponivel": s.quantidade > 0,
         "quantidadeDisponivel": s.quantidade} for s in rows if s.produto.ativo]}

@app.get("/produtos", tags=["Produtos"])
def list_products(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100), db: Session = Depends(get_db)):
    rows = db.scalars(select(Product).where(Product.ativo == True).order_by(Product.id).offset((page-1)*limit).limit(limit)).all()
    return {"page": page, "limit": limit, "items": [{"id": p.id, "nome": p.nome, "categoria": p.categoria, "preco": money(p.preco)} for p in rows]}

@app.post("/produtos", status_code=201, tags=["Produtos"])
def create_product(data: ProductCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("ADMIN", "GERENTE"))):
    product = Product(nome=data.nome, descricao=data.descricao, categoria=data.categoria, preco=data.preco, ativo=True)
    db.add(product); db.commit(); db.refresh(product)
    log_action(db, user.id, "PRODUTO_CADASTRADO", "PRODUTO", product.id)
    db.commit()
    return {"id": product.id, "nome": product.nome, "preco": money(product.preco)}

@app.get("/estoque/unidades/{unit_id}", tags=["Estoque"])
def get_stock(unit_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("ADMIN", "GERENTE", "ATENDENTE", "COZINHA"))):
    rows = db.scalars(select(UnitStock).options(joinedload(UnitStock.produto)).where(UnitStock.unidade_id == unit_id)).all()
    if not rows and not db.get(Unit, unit_id):
        raise HTTPException(404, {"error": "UNIDADE_NAO_ENCONTRADA", "message": "Unidade não encontrada."})
    return [{"produtoId": s.produto_id, "produto": s.produto.nome, "quantidade": s.quantidade, "quantidadeMinima": s.quantidade_minima} for s in rows]

@app.post("/estoque/unidades/{unit_id}/movimentacoes", tags=["Estoque"])
def stock_movement(unit_id: int, data: StockMovementIn, db: Session = Depends(get_db), user: User = Depends(require_roles("ADMIN", "GERENTE"))):
    stock = db.scalar(select(UnitStock).where(UnitStock.unidade_id == unit_id, UnitStock.produto_id == data.produtoId))
    if not stock:
        raise HTTPException(404, {"error": "ESTOQUE_NAO_ENCONTRADO", "message": "Produto não cadastrado no estoque desta unidade."})
    if data.tipo == "SAIDA" and stock.quantidade < data.quantidade:
        raise HTTPException(409, {"error": "ESTOQUE_INSUFICIENTE", "message": "A saída excede o saldo disponível.",
                                  "details": [{"field": "quantidade", "issue": f"Disponível: {stock.quantidade}"}]})
    stock.quantidade += data.quantidade if data.tipo == "ENTRADA" else -data.quantidade
    log_action(db, user.id, "ESTOQUE_" + data.tipo, "ESTOQUE_UNIDADE", stock.id,
               {"unidadeId": unit_id, "produtoId": data.produtoId, "quantidade": data.quantidade})
    db.commit()
    return {"unidadeId": unit_id, "produtoId": data.produtoId, "tipo": data.tipo, "saldoAtual": stock.quantidade}

@app.post("/pedidos", status_code=201, tags=["Pedidos"])
def create_order(data: OrderCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("CLIENTE"))):
    if data.idempotencyKey:
        prior = db.scalar(select(Order).where(Order.usuario_id == user.id, Order.chave_idempotencia == data.idempotencyKey))
        if prior:
            return order_payload(find_order(db, prior.id))
    unit = db.get(Unit, data.unidadeId)
    if not unit or not unit.ativa:
        raise HTTPException(404, {"error": "UNIDADE_NAO_ENCONTRADA", "message": "Unidade não encontrada ou inativa."})
    quantities = {}
    for line in data.itens:
        quantities[line.produtoId] = quantities.get(line.produtoId, 0) + line.quantidade
    stock_map = {}
    product_map = {}
    for product_id, qty in quantities.items():
        product = db.get(Product, product_id)
        stock = db.scalar(select(UnitStock).where(UnitStock.unidade_id == data.unidadeId, UnitStock.produto_id == product_id))
        if not product or not product.ativo or not stock:
            raise HTTPException(404, {"error": "PRODUTO_NAO_ENCONTRADO", "message": f"Produto {product_id} não encontrado nesta unidade."})
        if stock.quantidade < qty:
            raise HTTPException(409, {"error": "ESTOQUE_INSUFICIENTE", "message": "Não há quantidade suficiente para um ou mais itens.",
                                      "details": [{"field": f"itens.produtoId.{product_id}", "issue": f"Solicitado: {qty}; disponível: {stock.quantidade}"}]})
        stock_map[product_id] = stock
        product_map[product_id] = product
    total = money(sum(product_map[pid].preco * qty for pid, qty in quantities.items()))
    order = Order(usuario_id=user.id, unidade_id=data.unidadeId, canal_pedido=data.canalPedido.value,
                  status="AGUARDANDO_PAGAMENTO", forma_pagamento=data.formaPagamento, total=total,
                  chave_idempotencia=data.idempotencyKey)
    db.add(order); db.flush()
    for product_id, qty in quantities.items():
        product = product_map[product_id]
        stock_map[product_id].quantidade -= qty
        db.add(OrderItem(pedido_id=order.id, produto_id=product_id, quantidade=qty,
                         preco_unitario=product.preco, subtotal=money(product.preco * qty)))
    log_action(db, user.id, "PEDIDO_CRIADO_ESTOQUE_RESERVADO", "PEDIDO", order.id,
               {"canalPedido": order.canal_pedido, "total": total})
    db.commit()
    return order_payload(find_order(db, order.id))

@app.get("/pedidos", tags=["Pedidos"])
def list_orders(canalPedido: str | None = None, status: str | None = None, page: int = Query(1, ge=1),
                limit: int = Query(10, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Order).options(joinedload(Order.itens).joinedload(OrderItem.produto)).order_by(Order.criado_em.desc())
    if user.perfil == "CLIENTE":
        stmt = stmt.where(Order.usuario_id == user.id)
    if canalPedido:
        if canalPedido not in {"APP", "TOTEM", "BALCAO", "PICKUP", "WEB"}:
            raise HTTPException(422, {"error": "CANAL_INVALIDO", "message": "canalPedido deve ser APP, TOTEM, BALCAO, PICKUP ou WEB."})
        stmt = stmt.where(Order.canal_pedido == canalPedido)
    if status:
        stmt = stmt.where(Order.status == status)
    rows = db.scalars(stmt.offset((page-1)*limit).limit(limit)).unique().all()
    return {"page": page, "limit": limit, "items": [order_payload(o) for o in rows]}

@app.get("/pedidos/{order_id}", tags=["Pedidos"])
def get_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    order = find_order(db, order_id); ensure_can_view_order(order, user)
    return order_payload(order)

@app.post("/pagamentos/mock", tags=["Pagamentos"])
def mock_payment(data: PaymentMockIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    order = find_order(db, data.pedidoId); ensure_can_view_order(order, user)
    if user.perfil not in {"CLIENTE", "ADMIN", "GERENTE", "ATENDENTE"}:
        raise HTTPException(403, {"error": "PERMISSAO_NEGADA", "message": "Perfil sem permissão para solicitar pagamento."})
    payment, order = apply_payment(db, order, data.resultadoDesejado, user)
    return {"pagamentoId": payment.id, "pedidoId": order.id, "statusPagamento": payment.status,
            "statusPedido": order.status, "valor": money(payment.valor), "respostaGateway": payment.resposta}

@app.get("/pagamentos/{payment_id}", tags=["Pagamentos"])
def get_payment(payment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(404, {"error": "PAGAMENTO_NAO_ENCONTRADO", "message": "Pagamento não encontrado."})
    order = db.get(Order, payment.pedido_id); ensure_can_view_order(order, user)
    return {"pagamentoId": payment.id, "pedidoId": payment.pedido_id, "status": payment.status,
            "valor": money(payment.valor), "requisicao": payment.requisicao, "resposta": payment.resposta}

@app.patch("/pedidos/{order_id}/status", tags=["Pedidos"])
def update_order_status(order_id: int, data: UpdateOrderStatusIn, db: Session = Depends(get_db),
                        user: User = Depends(require_roles("ADMIN", "GERENTE", "COZINHA"))):
    order = find_order(db, order_id)
    target = data.status.value
    allowed = {"EM_PREPARO": {"PRONTO"}, "PRONTO": {"ENTREGUE"}}
    if target not in allowed.get(order.status, set()):
        raise HTTPException(409, {"error": "TRANSICAO_INVALIDA", "message": f"Não é permitido alterar de {order.status} para {target}."})
    order.status = target
    if target == "ENTREGUE":
        customer = db.get(User, order.usuario_id)
        credited = db.scalar(select(func.count(LoyaltyLedger.id)).where(LoyaltyLedger.pedido_id == order.id, LoyaltyLedger.tipo == "CREDITO"))
        if customer and customer.consentimento_fidelidade and not credited:
            points = int(order.total // 10)
            if points > 0:
                db.add(LoyaltyLedger(usuario_id=customer.id, pedido_id=order.id, tipo="CREDITO", pontos=points,
                                     descricao=f"Pontos pelo pedido {order.id}"))
    log_action(db, user.id, "PEDIDO_STATUS_" + target, "PEDIDO", order.id, {"status": target})
    db.commit()
    return order_payload(find_order(db, order.id))

@app.post("/pedidos/{order_id}/cancelamento", tags=["Pedidos"])
def cancel_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    order = find_order(db, order_id); ensure_can_view_order(order, user)
    if user.perfil not in {"CLIENTE", "ADMIN", "GERENTE"}:
        raise HTTPException(403, {"error": "PERMISSAO_NEGADA", "message": "Perfil sem permissão para cancelar."})
    if order.status != "AGUARDANDO_PAGAMENTO":
        raise HTTPException(409, {"error": "CANCELAMENTO_NAO_PERMITIDO", "message": "Após o pagamento, o cancelamento exige um fluxo de estorno não contemplado no MVP."})
    order.status = "CANCELADO"; restore_order_stock(db, order)
    log_action(db, user.id, "PEDIDO_CANCELADO", "PEDIDO", order.id)
    db.commit()
    return order_payload(find_order(db, order.id))

@app.get("/fidelidade/saldo", tags=["Fidelidade"])
def loyalty_balance(db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not user.consentimento_fidelidade:
        raise HTTPException(403, {"error": "CONSENTIMENTO_NECESSARIO", "message": "O cliente não autorizou participar do programa de fidelidade."})
    balance = db.scalar(select(func.coalesce(func.sum(LoyaltyLedger.pontos), 0)).where(LoyaltyLedger.usuario_id == user.id)) or 0
    return {"usuarioId": user.id, "saldoPontos": int(balance), "regraResgate": "100 pontos equivalem a R$ 5,00 de benefício demonstrativo."}

@app.get("/fidelidade/historico", tags=["Fidelidade"])
def loyalty_history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(LoyaltyLedger).where(LoyaltyLedger.usuario_id == user.id).order_by(LoyaltyLedger.criado_em.desc())).all()
    return [{"tipo": r.tipo, "pontos": r.pontos, "descricao": r.descricao, "criadoEm": r.criado_em.isoformat()} for r in rows]

@app.post("/fidelidade/resgates", tags=["Fidelidade"])
def redeem_points(data: RedeemIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not user.consentimento_fidelidade:
        raise HTTPException(403, {"error": "CONSENTIMENTO_NECESSARIO", "message": "É necessário consentimento para usar o programa."})
    if data.pontos % 100 != 0:
        raise HTTPException(422, {"error": "RESGATE_INVALIDO", "message": "O resgate deve ocorrer em múltiplos de 100 pontos."})
    balance = int(db.scalar(select(func.coalesce(func.sum(LoyaltyLedger.pontos), 0)).where(LoyaltyLedger.usuario_id == user.id)) or 0)
    if balance < data.pontos:
        raise HTTPException(409, {"error": "SALDO_INSUFICIENTE", "message": "O saldo de pontos é insuficiente."})
    db.add(LoyaltyLedger(usuario_id=user.id, tipo="RESGATE", pontos=-data.pontos,
                         descricao=f"Resgate de {data.pontos} pontos"))
    log_action(db, user.id, "PONTOS_RESGATADOS", "FIDELIDADE", user.id, {"pontos": data.pontos})
    db.commit()
    return {"pontosResgatados": data.pontos, "beneficioDemonstrativo": money(data.pontos // 100 * 5),
            "saldoRestante": balance - data.pontos}

@app.get("/auditoria", tags=["Auditoria"])
def list_audit(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), user: User = Depends(require_roles("ADMIN", "GERENTE"))):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.criado_em.desc()).offset((page-1)*limit).limit(limit)).all()
    return [{"id": r.id, "atorId": r.ator_id, "acao": r.acao, "entidade": r.entidade,
             "entidadeId": r.entidade_id, "metadados": r.metadados, "criadoEm": r.criado_em.isoformat()} for r in rows]
