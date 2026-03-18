"""
Customer Identification Module

Manages unified customer profiles across channels.
- Email address is the primary identifier
- Phone numbers (WhatsApp) are mapped to email addresses
- Supports cross-channel customer recognition
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class CustomerProfile:
    customer_id: str  # email address (primary key)
    email: str
    name: str | None = None
    phone: str | None = None
    channels_used: set[str] = field(default_factory=set)
    first_contact: str = ""
    last_contact: str = ""
    total_interactions: int = 0
    active_conversations: list[str] = field(default_factory=list)  # conversation IDs


class CustomerStore:
    """In-memory customer store for prototype. Will be PostgreSQL in production."""

    def __init__(self):
        # Primary index: email -> CustomerProfile
        self._customers: dict[str, CustomerProfile] = {}
        # Secondary index: phone -> email (for WhatsApp lookups)
        self._phone_to_email: dict[str, str] = {}

    def identify(
        self,
        email: str | None = None,
        phone: str | None = None,
        name: str | None = None,
        channel: str = "web_form",
    ) -> CustomerProfile:
        """
        Identify or create a customer from available identifiers.

        Priority: email > phone lookup > create new
        """
        now = datetime.now(timezone.utc).isoformat()

        # Try email first
        if email and email in self._customers:
            customer = self._customers[email]
            customer.channels_used.add(channel)
            customer.last_contact = now
            customer.total_interactions += 1
            # Update phone mapping if we now have a phone
            if phone and not customer.phone:
                customer.phone = phone
                self._phone_to_email[phone] = email
            # Update name if we now have one
            if name and not customer.name:
                customer.name = name
            return customer

        # Try phone lookup (for WhatsApp where email may not be immediately available)
        if phone and phone in self._phone_to_email:
            existing_email = self._phone_to_email[phone]
            customer = self._customers[existing_email]
            customer.channels_used.add(channel)
            customer.last_contact = now
            customer.total_interactions += 1
            # If we now have the email and it differs, keep original
            if name and not customer.name:
                customer.name = name
            return customer

        # Create new customer
        if not email:
            # WhatsApp with no email - use phone as temporary ID
            email = f"whatsapp:{phone}" if phone else f"unknown:{now}"

        customer = CustomerProfile(
            customer_id=email,
            email=email,
            name=name,
            phone=phone,
            channels_used={channel},
            first_contact=now,
            last_contact=now,
            total_interactions=1,
        )
        self._customers[email] = customer

        if phone:
            self._phone_to_email[phone] = email

        return customer

    def get_by_email(self, email: str) -> CustomerProfile | None:
        return self._customers.get(email)

    def get_by_phone(self, phone: str) -> CustomerProfile | None:
        email = self._phone_to_email.get(phone)
        if email:
            return self._customers.get(email)
        return None

    def get_all(self) -> list[CustomerProfile]:
        return list(self._customers.values())

    def count(self) -> int:
        return len(self._customers)
