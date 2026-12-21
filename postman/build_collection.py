import json
from pathlib import Path

base = "{{baseUrl}}"
def req(name, method, path, body=None, token=None, tests=None, prerequest=None, description=""):
    headers=[]
    if body is not None: headers.append({"key":"Content-Type","value":"application/json"})
    if token: headers.append({"key":"Authorization","value":f"Bearer {{{{{token}}}}}"})
    raw = json.dumps(body, ensure_ascii=False, indent=2) if body is not None else None
    url = {"raw": base + path, "host":["{{baseUrl}}"], "path":path.strip("/").split("/") if path.strip("/") else []}
    if "?" in path:
        main, query = path.split("?",1)
        url={"raw":base+path,"host":["{{baseUrl}}"],"path":main.strip("/").split("/"),"query":[{"key":x.split("=",1)[0],"value":x.split("=",1)[1]} for x in query.split("&")]}
    item={"name":name,"request":{"method":method,"header":headers,"url":url,"description":description}}
    if raw is not None: item["request"]["body"]={"mode":"raw","raw":raw,"options":{"raw":{"language":"json"}}}
    event=[]
    if prerequest: event.append({"listen":"prerequest","script":{"type":"text/javascript","exec":prerequest.splitlines()}})
    if tests: event.append({"listen":"test","script":{"type":"text/javascript","exec":tests.splitlines()}})
    if event:item["event"]=event
    return item

def folder(name, items): return {"name":name,"item":items}

login_client=req("T01 - Login válido do cliente", "POST", "/auth/login", {"email":"cliente@raizes.com.br","senha":"Cliente123!"}, tests='''pm.test("status 200", () => pm.response.to.have.status(200));
const body = pm.response.json();
pm.collectionVariables.set("clientToken", body.accessToken);
pm.test("retorna JWT e perfil CLIENTE", () => pm.expect(body.user.perfil).to.eql("CLIENTE"));''')
login_kitchen=req("T02 - Login válido da cozinha", "POST", "/auth/login", {"email":"cozinha@raizes.com.br","senha":"Cozinha123!"}, tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.collectionVariables.set("kitchenToken", pm.response.json().accessToken);''')
login_manager=req("T03 - Login válido do gerente", "POST", "/auth/login", {"email":"gerente@raizes.com.br","senha":"Gerente123!"}, tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.collectionVariables.set("managerToken", pm.response.json().accessToken);''')
items_auth = [login_client, login_kitchen, login_manager]
items_public = [
    req("T04 - Listar unidades", "GET", "/unidades", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("há unidade de demonstração", () => pm.expect(pm.response.json().length).to.be.above(0));'''),
    req("T05 - Consultar cardápio por unidade", "GET", "/unidades/1/cardapio", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("cardápio contém produtos", () => pm.expect(pm.response.json().produtos.length).to.be.above(0));''')
]
items_pedidos = [
    req("T06 - Listar pedidos sem token (401)", "GET", "/pedidos", tests='''pm.test("status 401", () => pm.response.to.have.status(401));
pm.test("erro padronizado", () => pm.expect(pm.response.json()).to.have.property("error"));'''),
    req("T07 - Criar pedido válido pelo APP", "POST", "/pedidos", {"unidadeId":1,"canalPedido":"APP","itens":[{"produtoId":1,"quantidade":2}],"formaPagamento":"MOCK","idempotencyKey":"postman-pedido-app-001"}, "clientToken", tests='''pm.test("status 201", () => pm.response.to.have.status(201));
const body = pm.response.json();
pm.collectionVariables.set("orderId", body.pedidoId);
pm.test("pedido registra canalPedido", () => pm.expect(body.canalPedido).to.eql("APP"));
pm.test("status inicial aguardando pagamento", () => pm.expect(body.status).to.eql("AGUARDANDO_PAGAMENTO"));'''),
    req("T08 - Filtrar pedidos por canalPedido", "GET", "/pedidos?canalPedido=APP&status=AGUARDANDO_PAGAMENTO", token="clientToken", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("filtro mantém canal APP", () => pm.expect(pm.response.json().items.every(x => x.canalPedido === "APP")).to.eql(true));'''),
    req("T09 - Atualizar pedido para PRONTO (cozinha)", "PATCH", "/pedidos/{{orderId}}/status", {"status":"PRONTO"}, "kitchenToken", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("pedido pronto", () => pm.expect(pm.response.json().status).to.eql("PRONTO"));''', description="Execute depois do pagamento aprovado."),
    req("T10 - Atualizar pedido para ENTREGUE (cozinha)", "PATCH", "/pedidos/{{orderId}}/status", {"status":"ENTREGUE"}, "kitchenToken", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("pedido entregue", () => pm.expect(pm.response.json().status).to.eql("ENTREGUE"));'''),
    req("T11 - Consultar saldo de fidelidade", "GET", "/fidelidade/saldo", token="clientToken", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("saldo numérico", () => pm.expect(pm.response.json().saldoPontos).to.be.a("number"));'''),
    req("T12 - Criar pedido sem canalPedido (422)", "POST", "/pedidos", {"unidadeId":1,"itens":[{"produtoId":1,"quantidade":1}]}, "clientToken", tests='''pm.test("status 422", () => pm.response.to.have.status(422));
pm.test("erro padronizado", () => pm.expect(pm.response.json().error).to.eql("DADOS_INVALIDOS"));'''),
    req("T13 - Pedido com estoque insuficiente (409)", "POST", "/pedidos", {"unidadeId":1,"canalPedido":"TOTEM","itens":[{"produtoId":1,"quantidade":999}]}, "clientToken", tests='''pm.test("status 409", () => pm.response.to.have.status(409));
pm.test("erro de estoque", () => pm.expect(pm.response.json().error).to.eql("ESTOQUE_INSUFICIENTE"));'''),
    req("T14 - Produto inexistente na unidade (404)", "POST", "/pedidos", {"unidadeId":1,"canalPedido":"WEB","itens":[{"produtoId":99999,"quantidade":1}]}, "clientToken", tests='''pm.test("status 404", () => pm.response.to.have.status(404));
pm.test("erro de produto", () => pm.expect(pm.response.json().error).to.eql("PRODUTO_NAO_ENCONTRADO"));'''),
    req("T15 - Cliente sem permissão para movimentar estoque (403)", "POST", "/estoque/unidades/1/movimentacoes", {"produtoId":1,"tipo":"ENTRADA","quantidade":5}, "clientToken", tests='''pm.test("status 403", () => pm.response.to.have.status(403));
pm.test("erro de permissão", () => pm.expect(pm.response.json().error).to.eql("PERMISSAO_NEGADA"));'''),
    req("T16 - Criar pedido para cenário de pagamento recusado", "POST", "/pedidos", {"unidadeId":1,"canalPedido":"WEB","itens":[{"produtoId":3,"quantidade":1}],"idempotencyKey":"postman-pedido-recusado-001"}, "clientToken", tests='''pm.test("status 201", () => pm.response.to.have.status(201));
pm.collectionVariables.set("rejectedOrderId", pm.response.json().pedidoId);'''),
    req("T17 - Pagamento mock recusado", "POST", "/pagamentos/mock", {"pedidoId":"{{rejectedOrderId}}","resultadoDesejado":"RECUSADO"}, "clientToken", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("pagamento recusado", () => pm.expect(pm.response.json().statusPagamento).to.eql("RECUSADO"));
pm.test("pedido cancelado", () => pm.expect(pm.response.json().statusPedido).to.eql("CANCELADO"));''')
]
items_payment = [
    req("T18 - Pagamento mock aprovado", "POST", "/pagamentos/mock", {"pedidoId":"{{orderId}}","resultadoDesejado":"APROVADO"}, "clientToken", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("pagamento aprovado", () => pm.expect(pm.response.json().statusPagamento).to.eql("APROVADO"));
pm.test("pedido encaminhado ao preparo", () => pm.expect(pm.response.json().statusPedido).to.eql("EM_PREPARO"));''', description="Execute após T07 e antes das atualizações da cozinha."),
    req("T19 - Consultar auditoria (gerente)", "GET", "/auditoria?page=1&limit=20", token="managerToken", tests='''pm.test("status 200", () => pm.response.to.have.status(200));
pm.test("lista de eventos", () => pm.expect(pm.response.json()).to.be.an("array"));''')
]
collection={
  "info":{"name":"Raízes do Nordeste - API Back-End","_postman_id":"d5e7e14c-b541-43b5-8f4a-e32b5de0d260","description":"Coleção de validação do MVP. Executar login primeiro; depois fluxo de pedido/pagamento/status. Requer seed local.","schema":"https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
  "variable":[{"key":"baseUrl","value":"http://127.0.0.1:8000"},{"key":"clientToken","value":""},{"key":"kitchenToken","value":""},{"key":"managerToken","value":""},{"key":"orderId","value":""},{"key":"rejectedOrderId","value":""}],
  "item":[folder("01 - Autenticação",items_auth),folder("02 - Consulta pública",items_public),folder("03 - Pedidos e regras de negócio",items_pedidos),folder("04 - Pagamentos e auditoria",items_payment)]
}
Path(__file__).with_name("Raizes_do_Nordeste.postman_collection.json").write_text(json.dumps(collection,ensure_ascii=False,indent=2),encoding="utf-8")
print("Coleção Postman criada com 19 requisições.")
