-- Chỉ dùng database thực nghiệm. Không DROP database hoặc bảng của app.
CREATE DATABASE IF NOT EXISTS dbms_concurrency CHARACTER SET utf8mb4;
USE dbms_concurrency;
CREATE TABLE IF NOT EXISTS products (
    id BIGINT NOT NULL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    stock INT NOT NULL,
    CONSTRAINT stock_nonnegative CHECK (stock >= 0)
) ENGINE=InnoDB;
-- Setup không ghi đè stock của sản phẩm đã có. Reset dùng common/database.py.
INSERT IGNORE INTO products (id, name, stock) VALUES
    (1, 'Demo product 1', 1),
    (2, 'Demo product 2', 10);
