from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_roles
from ..models import Item, ItemStatus, ItemType, Role, StockTransaction, TxType, User
from ..schemas import ItemCreate, ItemOut, StockReceive, ItemUpdate
from ..services import get_or_create_type, log_action 

router = APIRouter(prefix="/items", tags=["items"])


@router.get("/types", response_model=list[dict])
def list_types(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
):
    types = db.scalars(select(ItemType).order_by(ItemType.type_name)).all()
    return [{"type_id": t.type_id, "type_name": t.type_name} for t in types]


@router.post("", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(Role.STORE_MANAGER)),
):
    if db.scalar(select(Item).where(Item.serial_number == payload.serial_number)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An item with this serial number already exists",
        )

    item_type = get_or_create_type(db, payload.type_id, payload.type_name)

    item = Item(
        item_name=payload.item_name,
        type_id=item_type.type_id,
        price=payload.price,
        serial_number=payload.serial_number,
        quantity_available=payload.quantity_available,
        created_by=manager.user_id,
        branch_id=manager.branch_id,
    )
    db.add(item)
    db.flush()

    if item.quantity_available > 0:
        db.add(
            StockTransaction(
                item_id=item.item_id,
                transaction_type=TxType.RECEIVED,
                quantity=item.quantity_available,
                performed_by=manager.user_id,
            )
        )
    
    log_action(db, manager.user_id, "CREATE_ITEM", f"Created item '{item.item_name}' (ID: {item.item_id})")

    db.commit()
    db.refresh(item)
    return item


@router.get("", response_model=list[ItemOut])
def list_items(
    active_only: bool = True,
    search: str | None = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    q = select(Item).order_by(Item.item_name).limit(limit)
    if active_only:
        q = q.where(Item.status == ItemStatus.ACTIVE)
    if search:
        like = f"%{search}%"
        q = q.where(Item.item_name.ilike(like) | Item.serial_number.ilike(like))
        
    if current.role != Role.ADMIN:
        q = q.where(Item.branch_id == current.branch_id)
        
    return db.scalars(q).all()


@router.get("/{item_id}", response_model=ItemOut)
def get_item(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    return item


@router.post("/{item_id}/receive", response_model=ItemOut)
def receive_stock(
    item_id: int,
    payload: StockReceive,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(Role.STORE_MANAGER)),
):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")

    item.quantity_available += payload.quantity
    db.add(
        StockTransaction(
            item_id=item.item_id,
            transaction_type=TxType.RECEIVED,
            quantity=payload.quantity,
            performed_by=manager.user_id,
        )
    )
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{item_id}/deactivate", response_model=ItemOut)
def deactivate_item(
    item_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.STORE_MANAGER)),
):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    item.status = ItemStatus.INACTIVE
    db.commit()
    db.refresh(item)
    return item
    
    
    
@router.put("/{item_id}", response_model=ItemOut)
def update_item(
    item_id: int,
    payload: ItemUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles(Role.STORE_MANAGER, Role.ADMIN)),
):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")

    # Branch security check (Admins can bypass)
    if manager.role != Role.ADMIN and item.branch_id != manager.branch_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only edit items in your own branch")

    # 1. Check for duplicate serial number
    if payload.serial_number and payload.serial_number != item.serial_number:
        existing = db.scalar(select(Item).where(Item.serial_number == payload.serial_number))
        if existing:
            raise HTTPException(status.HTTP_409_CONFLICT, "An item with this serial number already exists")
        item.serial_number = payload.serial_number

    # 2. Update basic fields
    if payload.item_name: item.item_name = payload.item_name
    if payload.price is not None: item.price = payload.price
    
    if payload.type_name:
        item_type = get_or_create_type(db, None, payload.type_name)
        item.type_id = item_type.type_id

    # 3. Handle Quantity Adjustments (Log to ledger so snapshots stay accurate)
    if payload.quantity_available is not None and payload.quantity_available != item.quantity_available:
        diff = payload.quantity_available - item.quantity_available
        
        # Log the difference as an adjustment
        db.add(
            StockTransaction(
                item_id=item.item_id,
                transaction_type=TxType.ADJUSTMENT,
                quantity=diff,  # can be positive or negative
                performed_by=manager.user_id,
            )
        )
        item.quantity_available = payload.quantity_available
    
    log_action(db, manager.user_id, "UPDATE_ITEM", f"Updated item '{item.item_name}' (ID: {item.item_id})")
    db.commit()
    db.refresh(item)
    return item