CREATE DATABASE IF NOT EXISTS benchmark_db;
USE benchmark_db;

DROP TABLE IF EXISTS products;

CREATE TABLE products (
    id INT NOT NULL,
    sku VARCHAR(20) NOT NULL,
    name VARCHAR(120) NOT NULL,
    category VARCHAR(30) NOT NULL,
    price DECIMAL(10,2) NOT NULL,
    status VARCHAR(20) NOT NULL,
    created_at DATETIME NOT NULL,
    rating DECIMAL(2,1) NOT NULL,
    tags JSON NOT NULL,
    description VARCHAR(500) NOT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB;
