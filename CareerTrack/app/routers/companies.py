from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies import get_current_user
from app.models.company import Company
from app.models.user import User

router = APIRouter(prefix="/api/companies", tags=["Companies"])


@router.get("")
def list_companies(q: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Company).filter(Company.is_archived.is_(False))
    if q:
        query = query.filter(Company.name.ilike(f"%{q.strip()}%"))
    companies = query.order_by(Company.name.asc()).all()
    return {
        "success": True,
        "data": [
            {
                "id": c.id,
                "name": c.name,
                "website": c.website,
                "industry": c.industry,
                "location": c.location,
            }
            for c in companies
        ],
    }
