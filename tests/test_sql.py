import os
from decimal import Decimal

import pyodbc
import pytest

from hr_leave.database import read_balance


@pytest.mark.skipif(not os.environ.get("TEST_SQL_CONNECTION"), reason="Synthetic SQL Server not configured")
def test_seeded_database_read_only():
    with pyodbc.connect(os.environ["TEST_SQL_CONNECTION"]) as conn:
        own = read_balance(conn, "00000000-0000-0000-0000-000000000042")
        other = read_balance(conn, "00000000-0000-0000-0000-000000000277")
        assert own.employee_id == "E1042" and own.days == Decimal("12.50")
        assert other.employee_id == "E2077" and other.days == Decimal("7.00")
        assert read_balance(conn, "00000000-0000-0000-0000-000000000999") is None
        with pytest.raises(pyodbc.Error):
            conn.cursor().execute("UPDATE dbo.leave_balances SET vacation_days = 99")
