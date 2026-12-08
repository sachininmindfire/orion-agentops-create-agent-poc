from dataclasses import dataclass
from decimal import Decimal
from contextlib import closing
import os
import struct
from uuid import UUID

import pyodbc
from azure.identity import DefaultAzureCredential


@dataclass(frozen=True)
class Balance:
    employee_id: str
    days: Decimal


def get_leave_balance(object_id: str) -> Balance | None:
    object_id = str(UUID(object_id))
    server = os.environ["SQL_SERVER"]
    database = os.environ["SQL_DATABASE"]
    # Token authentication avoids passwords in connection strings and workflows.
    token = DefaultAzureCredential().get_token("https://database.windows.net/.default").token
    token_bytes = token.encode("utf-16-le")
    token_struct = struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)
    connection_string = (
        "Driver={ODBC Driver 18 for SQL Server};"
        f"Server=tcp:{server},1433;Database={database};Encrypt=yes;"
        "TrustServerCertificate=no;Connection Timeout=15;"
    )
    with closing(pyodbc.connect(connection_string, attrs_before={1256: token_struct})) as conn:
        return read_balance(conn, object_id)


def read_balance(conn, object_id: str) -> Balance | None:
    object_id = str(UUID(object_id))
    row = conn.cursor().execute(
        "SELECT employee_id, vacation_days FROM dbo.leave_balances WHERE entra_object_id = ?",
        object_id,
    ).fetchone()
    return Balance(row.employee_id, row.vacation_days) if row else None
