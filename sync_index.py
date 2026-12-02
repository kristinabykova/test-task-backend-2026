from collections import defaultdict


class SyncIndex:
    def __init__(self, resolve=None):
        self.resolve = resolve or (lambda value: value)
        self.by_id: dict[int, int] = {}
        self.by_login: dict[str, set[int]] = defaultdict(set)
        self.logins: dict[int, str | None] = {}

    def add(
        self,
        crm_id: int,
        login: str | None,
        abstract_customer_id: int,
    ) -> None:
        old_login = self.logins.get(crm_id)

        if old_login:
            self.by_login[old_login].discard(crm_id)

        self.by_id[crm_id] = abstract_customer_id
        self.logins[crm_id] = login

        if login:
            self.by_login[login].add(crm_id)

    def find_by_id(self, crm_id: int) -> int | None:
        return self.resolve(self.by_id.get(crm_id))

    def find_by_login(self, login: str | None) -> int | None:
        if not login:
            return None

        customer_ids = {
            self.resolve(self.by_id[crm_id]) for crm_id in self.by_login.get(login, ())
        }

        if len(customer_ids) == 1:
            return next(iter(customer_ids))

        return None
