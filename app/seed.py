from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import (
    Branch,
    Item,
    ItemType,
    Role,
    StockTransaction,
    TxType,
    User,
)
from .security import hash_password


def main() -> None:
    # 1. Create tables if they don't exist
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    
    try:
        # Check if database is already seeded to prevent duplicates
        if db.scalar(select(User).limit(1)):
            print("Database already contains users — skipping seed.")
            return

        # 2. Create Branches
        hq = Branch(branch_name="Head Office", location="Addis Ababa")
        b2 = Branch(branch_name="Branch Two", location="Adama")
        db.add_all([hq, b2])
        db.flush()

        # 3. Create Users (Password is 'password123' for all)
        users = [
                        User(username="admin", full_name="System Admin", email="admin@example.com",
                             password_hash=hash_password("password123"),
                             role=Role.ADMIN, branch_id=hq.branch_id),
                             
                        User(username="alice", full_name="Alice Employee", email="alice@example.com",
                             password_hash=hash_password("password123"),
                             role=Role.EMPLOYEE, branch_id=hq.branch_id),
                        
                        User(username="bob", full_name="Bob Employee", email="bob@example.com",
                             password_hash=hash_password("password123"),
                             role=Role.EMPLOYEE, branch_id=b2.branch_id), 
                        
                        User(username="store1", full_name="Sam Store", email="store@example.com",
                             password_hash=hash_password("password123"),
                             role=Role.STORE_MANAGER, branch_id=hq.branch_id),
                        
                        User(username="store2", full_name="Sarah Store 2", email="store2@example.com",
                             password_hash=hash_password("password123"),
                             role=Role.STORE_MANAGER, branch_id=b2.branch_id),
                        
                        User(username="branch1", full_name="Bella Branch", email="branch@example.com",
                             password_hash=hash_password("password123"),
                             role=Role.BRANCH_MANAGER, branch_id=hq.branch_id),
                ]
        db.add_all(users)
        db.flush()

        # 4. Create Item Types
        office = ItemType(type_name="Office Supplies")
        electronics = ItemType(type_name="Electronics")
        db.add_all([office, electronics])
        db.flush()

        # 5. Create Items (Owned by Sam Store, assigned to HQ branch)
        store = next(u for u in users if u.email == "store@example.com")
        
        items = [
            Item(item_name="A4 Paper Ream", type_id=office.type_id,
                 price=Decimal("5.50"), serial_number="OFF-A4-001",
                 quantity_available=200, created_by=store.user_id,
                 branch_id=store.branch_id),
                 
            Item(item_name="Ballpoint Pen (Box)", type_id=office.type_id,
                 price=Decimal("12.00"), serial_number="OFF-PEN-002",
                 quantity_available=80, created_by=store.user_id,
                 branch_id=store.branch_id),
                 
            Item(item_name="USB-C Cable", type_id=electronics.type_id,
                 price=Decimal("8.75"), serial_number="ELE-USBC-003",
                 quantity_available=50, created_by=store.user_id,
                 branch_id=store.branch_id),
                 
            Item(item_name="Wireless Mouse", type_id=electronics.type_id,
                 price=Decimal("22.00"), serial_number="ELE-MSE-004",
                 quantity_available=30, created_by=store.user_id,
                 branch_id=store.branch_id),
        ]
        db.add_all(items)
        db.flush()

        # 6. Create initial Stock Transactions (Backdated to last month)
        # This ensures your "Generate Last Month's Snapshot" math works correctly.
        now = datetime.utcnow()
        first_of_this_month = now.replace(day=1, hour=10, minute=0, second=0, microsecond=0)
        prev_month_date = (first_of_this_month - timedelta(days=1)).replace(day=1)

        for item in items:
            tx = StockTransaction(
                item_id=item.item_id,
                transaction_type=TxType.RECEIVED,
                quantity=item.quantity_available,
                performed_by=store.user_id
            )
            tx.created_at = prev_month_date  # Force the date to last month
            db.add(tx)

        # Save everything to the database
        db.commit()
        
        print("✅ Seed complete. Demo users (password: password123):")
        print("  admin@example.com  (ADMIN)")
        print("  alice@example.com  (EMPLOYEE - Branch 1)")
        print("  bob@example.com    (EMPLOYEE - Branch 2)")
        print("  store@example.com  (STORE_MANAGER - Branch 1)")
        print("  store2@example.com (STORE_MANAGER - Branch 2)")
        print("  branch@example.com (BRANCH_MANAGER)")
        
    finally:
        db.close()


if __name__ == "__main__":
    main()