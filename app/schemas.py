from enum import Enum
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

class Role(str, Enum):
    CLIENTE = "CLIENTE"
    ATENDENTE = "ATENDENTE"
    COZINHA = "COZINHA"
    GERENTE = "GERENTE"
    ADMIN = "ADMIN"

class Channel(str, Enum):
    APP = "APP"
    TOTEM = "TOTEM"
    BALCAO = "BALCAO"
    PICKUP = "PICKUP"
    WEB = "WEB"

class OrderStatus(str, Enum):
    AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO"
    EM_PREPARO = "EM_PREPARO"
    PRONTO = "PRONTO"
    ENTREGUE = "ENTREGUE"
    CANCELADO = "CANCELADO"

class RegisterIn(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    email: EmailStr
    senha: str = Field(min_length=8, max_length=100)
    consentimentoFidelidade: bool = False

class LoginIn(BaseModel):
    email: EmailStr
    senha: str

class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    endereco: str
    cidade: str
    ativa: bool

class ProductCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=140)
    descricao: str = ""
    categoria: str = Field(min_length=2, max_length=80)
    preco: float = Field(gt=0)

class OrderItemIn(BaseModel):
    produtoId: int = Field(gt=0)
    quantidade: int = Field(gt=0, le=50)

class OrderCreate(BaseModel):
    unidadeId: int = Field(gt=0)
    canalPedido: Channel
    itens: list[OrderItemIn] = Field(min_length=1)
    formaPagamento: str = "MOCK"
    idempotencyKey: str | None = Field(default=None, max_length=100)

class PaymentMockIn(BaseModel):
    pedidoId: int = Field(gt=0)
    resultadoDesejado: str
    @field_validator("resultadoDesejado")
    @classmethod
    def validate_result(cls, value):
        if value not in {"APROVADO", "RECUSADO"}:
            raise ValueError("resultadoDesejado deve ser APROVADO ou RECUSADO")
        return value

class UpdateOrderStatusIn(BaseModel):
    status: OrderStatus

class StockMovementIn(BaseModel):
    produtoId: int = Field(gt=0)
    tipo: str
    quantidade: int = Field(gt=0, le=10000)
    @field_validator("tipo")
    @classmethod
    def validate_type(cls, value):
        if value not in {"ENTRADA", "SAIDA"}:
            raise ValueError("tipo deve ser ENTRADA ou SAIDA")
        return value

class RedeemIn(BaseModel):
    pontos: int = Field(gt=0)
