CREATE TABLE dbo.leave_balances (
    entra_object_id uniqueidentifier NOT NULL PRIMARY KEY,
    employee_id varchar(32) NOT NULL UNIQUE,
    vacation_days decimal(8, 2) NOT NULL CHECK (vacation_days >= 0)
);
