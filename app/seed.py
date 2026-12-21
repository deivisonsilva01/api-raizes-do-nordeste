import os
from sqlalchemy import select
from app.database import SessionLocal
from app.models import User, Unit, Product, UnitStock
from app.security import hash_password

def main():
    db = SessionLocal()
    try:
        if not db.scalar(select(Unit).limit(1)):
            unit = Unit(nome="Raízes Recife - Unidade Centro", endereco="Avenida Exemplo, 100 - Centro", cidade="Recife/PE", ativa=True)
            db.add(unit); db.flush()
            products = [
                Product(nome="Baião de Dois", descricao="Arroz, feijão-de-corda e temperos regionais.", categoria="Prato principal", preco=24.90),
                Product(nome="Carne de Sol com Macaxeira", descricao="Carne de sol acompanhada de macaxeira.", categoria="Prato principal", preco=34.90),
                Product(nome="Tapioca de Queijo", descricao="Tapioca preparada na hora com queijo.", categoria="Lanche", preco=12.00),
            ]
            db.add_all(products); db.flush()
            for product, qty in zip(products, [50, 30, 60]):
                db.add(UnitStock(unidade_id=unit.id, produto_id=product.id, quantidade=qty, quantidade_minima=5))
        users = [
            ("Administrador Raízes", os.getenv("SEED_ADMIN_EMAIL", "admin@raizes.com.br"), os.getenv("SEED_ADMIN_PASSWORD", "Admin123!"), "ADMIN", True),
            ("Cliente Demonstração", os.getenv("SEED_CLIENT_EMAIL", "cliente@raizes.com.br"), os.getenv("SEED_CLIENT_PASSWORD", "Cliente123!"), "CLIENTE", True),
            ("Cozinha Demonstração", os.getenv("SEED_KITCHEN_EMAIL", "cozinha@raizes.com.br"), os.getenv("SEED_KITCHEN_PASSWORD", "Cozinha123!"), "COZINHA", False),
            ("Gerente Demonstração", os.getenv("SEED_MANAGER_EMAIL", "gerente@raizes.com.br"), os.getenv("SEED_MANAGER_PASSWORD", "Gerente123!"), "GERENTE", True),
        ]
        for nome, email, password, role, consent in users:
            if not db.scalar(select(User).where(User.email == email)):
                db.add(User(nome=nome, email=email, senha_hash=hash_password(password), perfil=role,
                            consentimento_fidelidade=consent))
        db.commit()
        print("Seed concluído. Unidade, cardápio, estoque e usuários de demonstração preparados.")
    finally:
        db.close()

if __name__ == "__main__":
    main()
