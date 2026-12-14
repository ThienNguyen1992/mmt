"""Thiết lập SQLAlchemy engine, phiên làm việc CSDL và tối ưu PRAGMA cho SQLite."""

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# Cho phép nhiều luồng FastAPI dùng chung kết nối khi chạy SQLite
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
# Engine kết nối cơ sở dữ liệu chính của ứng dụng
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)


def apply_sqlite_pragmas(dbapi_connection, _connection_record=None) -> None:
    """Bật chế độ WAL, kiểm tra khóa ngoại và thời gian chờ khóa cho kết nối SQLite.

    Ví dụ Input: dbapi_connection=<sqlite3.Connection>, _connection_record=None
    Ví dụ Output: None (đã cấu hình PRAGMA journal_mode=WAL, foreign_keys=ON, ...)
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


def register_sqlite_pragmas(target_engine) -> None:
    """Gắn hook thiết lập PRAGMA mỗi khi mở kết nối SQLite mới trên engine.

    Ví dụ Input: target_engine=<Engine(sqlite:///../openguard.db)>
    Ví dụ Output: None (đã đăng ký listener sự kiện 'connect' nếu dialect là sqlite)
    """
    if target_engine.dialect.name == "sqlite":
        event.listen(target_engine, "connect", apply_sqlite_pragmas)


register_sqlite_pragmas(engine)

# Factory tạo phiên làm việc (Session) gắn với engine
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Lớp cơ sở khai báo chung cho mọi ORM model của SQLAlchemy."""

    pass


def get_db() -> Generator[Session, None, None]:
    """Dependency cung cấp SQLAlchemy Session cho mỗi request và tự đóng sau khi xong.

    Ví dụ Input: Không có tham số (FastAPI gọi qua Depends(get_db))
    Ví dụ Output: Generator sinh ra đối tượng sqlalchemy.orm.Session
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
