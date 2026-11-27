from sqlalchemy import select

from src.accounts.models import User
from src.shared.dao import BaseDAO


class UserDAO(BaseDAO[User]):
    model = User

    def get_by_email(self, email: str) -> User | None:
        """Return the user with this email; pass it already lowercased."""
        return self.session.scalar(select(User).where(User.email == email))
