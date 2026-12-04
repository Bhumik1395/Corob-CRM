
ALTER TABLE users
  MODIFY COLUMN role ENUM('customer', 'corob_employee', 'admin') NOT NULL;


