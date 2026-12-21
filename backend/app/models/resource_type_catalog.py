"""Per-account inventory coverage, including types with no resource instances."""
from datetime import datetime
from sqlalchemy import DateTime,ForeignKey,Integer,String,Text,UniqueConstraint
from sqlalchemy.orm import Mapped,mapped_column
from app.database.base import Base

class CloudResourceTypeCatalog(Base):
    __tablename__='cloud_resource_type_catalog'
    __table_args__=(UniqueConstraint('account_id','native_type',name='uq_account_resource_native_type'),)
    id:Mapped[int]=mapped_column(primary_key=True)
    account_id:Mapped[int]=mapped_column(ForeignKey('cloud_accounts.id',ondelete='CASCADE'),index=True)
    cloud_type:Mapped[str]=mapped_column(String(32))
    native_type:Mapped[str]=mapped_column(String(256))
    resource_type:Mapped[str]=mapped_column(String(32),index=True)
    label:Mapped[str]=mapped_column(String(256))
    service:Mapped[str]=mapped_column(String(128))
    source:Mapped[str]=mapped_column(String(64))
    status:Mapped[str]=mapped_column(String(32))
    resource_count:Mapped[int|None]=mapped_column(Integer,nullable=True)
    message:Mapped[str|None]=mapped_column(Text,nullable=True)
    observed_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
