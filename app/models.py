from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(180), unique=True, index=True, nullable=False)
    senha_hash: Mapped[str] = mapped_column(String(300), nullable=False)
    perfil: Mapped[str] = mapped_column(String(20), default="CLIENTE", nullable=False)
    consentimento_fidelidade: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consentimento_atualizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

class Unit(Base):
    __tablename__ = "unidades"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    endereco: Mapped[str] = mapped_column(String(240), nullable=False)
    cidade: Mapped[str] = mapped_column(String(100), nullable=False)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

class Product(Base):
    __tablename__ = "produtos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(140), nullable=False)
    descricao: Mapped[str] = mapped_column(Text, default="", nullable=False)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False)
    preco: Mapped[float] = mapped_column(Float, nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

class UnitStock(Base):
    __tablename__ = "estoques_unidade"
    __table_args__ = (UniqueConstraint("unidade_id", "produto_id", name="uq_estoque_unidade_produto"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), nullable=False, index=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), nullable=False, index=True)
    quantidade: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quantidade_minima: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    produto: Mapped[Product] = relationship()
    unidade: Mapped[Unit] = relationship()

class Order(Base):
    __tablename__ = "pedidos"
    __table_args__ = (UniqueConstraint("usuario_id", "chave_idempotencia", name="uq_pedido_idempotencia"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False, index=True)
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), nullable=False, index=True)
    canal_pedido: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="AGUARDANDO_PAGAMENTO", nullable=False, index=True)
    forma_pagamento: Mapped[str] = mapped_column(String(20), default="MOCK", nullable=False)
    total: Mapped[float] = mapped_column(Float, nullable=False)
    chave_idempotencia: Mapped[str | None] = mapped_column(String(100), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    itens: Mapped[list["OrderItem"]] = relationship(back_populates="pedido", cascade="all, delete-orphan")
    usuario: Mapped[User] = relationship()
    unidade: Mapped[Unit] = relationship()

class OrderItem(Base):
    __tablename__ = "itens_pedido"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id", ondelete="CASCADE"), nullable=False, index=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), nullable=False)
    quantidade: Mapped[int] = mapped_column(Integer, nullable=False)
    preco_unitario: Mapped[float] = mapped_column(Float, nullable=False)
    subtotal: Mapped[float] = mapped_column(Float, nullable=False)
    produto: Mapped[Product] = relationship()
    pedido: Mapped[Order] = relationship(back_populates="itens")

class Payment(Base):
    __tablename__ = "pagamentos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"), nullable=False, unique=True, index=True)
    provedor: Mapped[str] = mapped_column(String(40), default="MOCK", nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    valor: Mapped[float] = mapped_column(Float, nullable=False)
    requisicao: Mapped[dict] = mapped_column(JSON, nullable=False)
    resposta: Mapped[dict] = mapped_column(JSON, nullable=False)
    referencia_externa: Mapped[str] = mapped_column(String(80), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

class LoyaltyLedger(Base):
    __tablename__ = "movimentacoes_fidelidade"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False, index=True)
    pedido_id: Mapped[int | None] = mapped_column(ForeignKey("pedidos.id"), nullable=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    pontos: Mapped[int] = mapped_column(Integer, nullable=False)
    descricao: Mapped[str] = mapped_column(String(240), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

class AuditLog(Base):
    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ator_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True, index=True)
    acao: Mapped[str] = mapped_column(String(80), nullable=False)
    entidade: Mapped[str] = mapped_column(String(80), nullable=False)
    entidade_id: Mapped[str] = mapped_column(String(80), nullable=False)
    metadados: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
