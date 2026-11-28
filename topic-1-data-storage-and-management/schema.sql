DROP DATABASE IF EXISTS exp;  -- đổi tên exp_b / exp_c tùy kịch bản
CREATE DATABASE exp CHARACTER SET utf8mb4;
USE exp;

CREATE TABLE customers (
  customer_id INT PRIMARY KEY,
  full_name VARCHAR(100),
  email VARCHAR(120),
  phone VARCHAR(40), 
  street VARCHAR(150), 
  city VARCHAR(80)) 
  ENGINE=InnoDB;

CREATE TABLE products (
  product_id INT PRIMARY KEY, 
  sku VARCHAR(20), 
  product_name VARCHAR(100),
  category VARCHAR(40), 
  current_price DECIMAL(12,2), 
  stock_qty INT) ENGINE=InnoDB;

CREATE TABLE orders (
  order_id BIGINT PRIMARY KEY, 
  customer_id INT NOT NULL, 
  order_date DATETIME NOT NULL,
  status VARCHAR(20) NOT NULL,
  shipping_street VARCHAR(150), 
  shipping_city VARCHAR(80),
  total_amount DECIMAL(12,2),
  CONSTRAINT fk_o_c FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
) ENGINE=InnoDB;

CREATE TABLE order_items (
  order_id BIGINT, 
  product_id INT, 
  quantity INT,
  unit_price DECIMAL(12,2), 
  line_total DECIMAL(12,2),
  PRIMARY KEY (order_id, product_id),
  CONSTRAINT fk_i_o FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
  CONSTRAINT fk_i_p FOREIGN KEY (product_id) REFERENCES products(product_id)
) ENGINE=InnoDB;