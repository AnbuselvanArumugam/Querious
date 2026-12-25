-- ============================================================
--  Northwind MySQL Database — Full Schema + Data Seed
-- ============================================================

USE northwind;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS order_details;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS shippers;
DROP TABLE IF EXISTS employees;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS categories;

-- Categories
CREATE TABLE categories (
  category_id   INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  category_name VARCHAR(100) NOT NULL,
  description   TEXT
);
INSERT INTO categories (category_name, description) VALUES
  ('Beverages','Soft drinks, coffees, teas, beers, and ales'),
  ('Condiments','Sweet and savory sauces, relishes, spreads'),
  ('Confections','Desserts, candies, and sweet breads'),
  ('Dairy Products','Cheeses'),
  ('Grains/Cereals','Breads, crackers, pasta, and cereal'),
  ('Meat/Poultry','Prepared meats'),
  ('Produce','Dried fruit and bean curd'),
  ('Seafood','Seaweed and fish');

-- Suppliers
CREATE TABLE suppliers (
  supplier_id  INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  company_name VARCHAR(150) NOT NULL,
  contact_name VARCHAR(100),
  country      VARCHAR(60),
  phone        VARCHAR(30)
);
INSERT INTO suppliers (company_name, contact_name, country, phone) VALUES
  ('Exotic Liquids','Charlotte Cooper','UK','(171) 555-2222'),
  ('New Orleans Cajun Delights','Shelley Burke','USA','(100) 555-4822'),
  ('Grandma Kellys Homestead','Regina Murphy','USA','(313) 555-5735'),
  ('Tokyo Traders','Yoshi Nagase','Japan','(03) 3555-5011'),
  ('Cooperativa de Quesos','Antonio del Valle','Spain','(98) 598 76 54'),
  ('Mayumis','Mayumi Ohno','Japan','(06) 431-7877'),
  ('Pavlova Ltd.','Ian Devling','Australia','(03) 444-2343'),
  ('Specialty Biscuits Ltd.','Peter Wilson','UK','(161) 555-4448'),
  ('PB Knackebrod AB','Lars Peterson','Sweden','031-987 65 43'),
  ('Refrescos Americanas','Carlos Diaz','Brazil','(11) 555 4640');

-- Customers
CREATE TABLE customers (
  customer_id   INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  company_name  VARCHAR(150) NOT NULL,
  contact_name  VARCHAR(100),
  contact_title VARCHAR(100),
  city          VARCHAR(60),
  country       VARCHAR(60),
  phone         VARCHAR(30)
);
INSERT INTO customers (company_name, contact_name, contact_title, city, country, phone) VALUES
  ('Alfreds Futterkiste','Maria Anders','Sales Representative','Berlin','Germany','030-0074321'),
  ('Ana Trujillo Emparedados','Ana Trujillo','Owner','Mexico D.F.','Mexico','(5) 555-4729'),
  ('Antonio Moreno Taqueria','Antonio Moreno','Owner','Mexico D.F.','Mexico','(5) 555-3932'),
  ('Around the Horn','Thomas Hardy','Sales Representative','London','UK','(171) 555-7788'),
  ('Berglunds snabbkop','Christina Berglund','Order Administrator','Lulea','Sweden','0921-12 34 65'),
  ('Blauer See Delikatessen','Hanna Moos','Sales Representative','Mannheim','Germany','0621-08460'),
  ('Blondel pere et fils','Frederique Citeaux','Marketing Manager','Strasbourg','France','88.60.15.31'),
  ('Bolido Comidas preparadas','Martin Sommer','Owner','Madrid','Spain','(91) 555 22 82'),
  ('Bon app','Laurence Lebihan','Owner','Marseille','France','91.24.45.40'),
  ('Bottom-Dollar Markets','Elizabeth Lincoln','Accounting Manager','Tsawassen','Canada','(604) 555-4729'),
  ('Bs Beverages','Victoria Ashworth','Sales Representative','London','UK','(171) 555-1212'),
  ('Cactus Comidas para llevar','Patricio Simpson','Sales Agent','Buenos Aires','Argentina','(1) 135-5555'),
  ('Centro comercial Moctezuma','Francisco Chang','Marketing Manager','Mexico D.F.','Mexico','(5) 555-3392'),
  ('Chop-suey Chinese','Yang Wang','Owner','Bern','Switzerland','0452-076545'),
  ('Comercio Mineiro','Pedro Afonso','Sales Associate','Sao Paulo','Brazil','(11) 555-7647'),
  ('Consolidated Holdings','Elizabeth Brown','Sales Representative','London','UK','(171) 555-2282'),
  ('Drachenblut Delikatessen','Sven Ottlieb','Order Administrator','Aachen','Germany','0241-039123'),
  ('Du monde entier','Janine Labrune','Owner','Nantes','France','40.67.88.88'),
  ('Eastern Connection','Ann Devon','Sales Agent','London','UK','(171) 555-0297'),
  ('Ernst Handel','Roland Mendel','Sales Manager','Graz','Austria','7675-3425'),
  ('Familia Arquibaldo','Aria Cruz','Marketing Assistant','Sao Paulo','Brazil','(11) 555-9857'),
  ('FISSA Fabrica Inter.','Diego Roel','Accounting Manager','Madrid','Spain','(91) 555 94 44'),
  ('Folies gourmandes','Martine Rance','Assistant Sales Agent','Lille','France','20.16.10.16'),
  ('Folk och fa HB','Maria Larsson','Owner','Bracke','Sweden','0695-34 67 21'),
  ('Frankenversand','Peter Franken','Marketing Manager','Munich','Germany','089-0877310'),
  ('France restauration','Carine Schmitt','Marketing Manager','Nantes','France','40.32.21.21'),
  ('Franchi S.p.A.','Paolo Accorti','Sales Representative','Torino','Italy','011-4988260'),
  ('Furia Bacalhau e Frutos do Mar','Lino Rodriguez','Sales Manager','Lisboa','Portugal','(1) 354-2534'),
  ('Galeria del gastronomo','Eduardo Saavedra','Marketing Manager','Barcelona','Spain','(93) 203 4560'),
  ('Godos Cocina Tipica','Jose Pedro Freyre','Sales Manager','Sevilla','Spain','(95) 555 82 82');

-- Employees
CREATE TABLE employees (
  employee_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  last_name   VARCHAR(60) NOT NULL,
  first_name  VARCHAR(60) NOT NULL,
  title       VARCHAR(100),
  hire_date   DATE,
  city        VARCHAR(60),
  country     VARCHAR(60)
);
INSERT INTO employees (last_name, first_name, title, hire_date, city, country) VALUES
  ('Davolio','Nancy','Sales Representative','2022-05-01','Seattle','USA'),
  ('Fuller','Andrew','Vice President Sales','2022-08-14','Tacoma','USA'),
  ('Leverling','Janet','Sales Representative','2022-04-01','Kirkland','USA'),
  ('Peacock','Margaret','Sales Representative','2021-05-03','Redmond','USA'),
  ('Buchanan','Steven','Sales Manager','2023-10-17','London','UK'),
  ('Suyama','Michael','Sales Representative','2023-10-17','London','UK'),
  ('King','Robert','Sales Representative','2024-01-02','London','UK'),
  ('Callahan','Laura','Inside Sales Coordinator','2024-03-05','Seattle','USA'),
  ('Dodsworth','Anne','Sales Representative','2024-11-15','London','UK');

-- Shippers
CREATE TABLE shippers (
  shipper_id   INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  company_name VARCHAR(100) NOT NULL,
  phone        VARCHAR(30)
);
INSERT INTO shippers (company_name, phone) VALUES
  ('Speedy Express','(503) 555-9831'),
  ('United Package','(503) 555-3199'),
  ('Federal Shipping','(503) 555-9931');

-- Products
CREATE TABLE products (
  product_id     INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  product_name   VARCHAR(150) NOT NULL,
  supplier_id    INT,
  category_id    INT,
  unit_price     DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  units_in_stock INT NOT NULL DEFAULT 0,
  units_on_order INT NOT NULL DEFAULT 0,
  discontinued   TINYINT(1) NOT NULL DEFAULT 0
);
INSERT INTO products (product_name, supplier_id, category_id, unit_price, units_in_stock, units_on_order, discontinued) VALUES
  ('Chai',1,1,18.00,39,0,0),
  ('Chang',1,1,19.00,17,40,0),
  ('Aniseed Syrup',1,2,10.00,13,70,0),
  ('Chef Antons Cajun Seasoning',2,2,22.00,53,0,0),
  ('Chef Antons Gumbo Mix',2,2,21.35,0,0,1),
  ('Grandmas Boysenberry Spread',3,2,25.00,120,0,0),
  ('Uncle Bobs Organic Pears',3,7,30.00,15,0,0),
  ('Northwoods Cranberry Sauce',3,2,40.00,6,0,0),
  ('Mishi Kobe Niku',4,6,97.00,29,0,1),
  ('Ikura',4,8,31.00,31,0,0),
  ('Queso Cabrales',5,4,21.00,22,30,0),
  ('Queso Manchego La Pastora',5,4,38.00,86,0,0),
  ('Konbu',6,8,6.00,24,0,0),
  ('Tofu',6,7,23.25,35,0,0),
  ('Genen Shouyu',6,2,15.50,39,0,0),
  ('Pavlova',7,3,17.45,29,0,0),
  ('Alice Mutton',7,6,39.00,0,0,1),
  ('Carnarvon Tigers',7,8,62.50,42,0,0),
  ('Teatime Chocolate Biscuits',8,3,9.20,25,0,0),
  ('Sir Rodneys Marmalade',8,3,81.00,40,0,0),
  ('Sir Rodneys Scones',8,3,10.00,3,40,0),
  ('Gustaf Knackebrod',9,5,21.00,104,0,0),
  ('Tunnbrod',9,5,9.00,61,0,0),
  ('Guarana Fantastica',10,1,4.50,20,0,1),
  ('NuNuCa Nuss-Nougat-Creme',10,3,14.00,76,0,0),
  ('Gumbar Gummibarchen',10,3,31.23,15,0,0),
  ('Schoggi Schokolade',10,3,43.90,49,0,0),
  ('Rossle Sauerkraut',1,7,45.60,26,0,1),
  ('Thuringer Rostbratwurst',2,6,123.79,0,0,1),
  ('Nord-Ost Matjeshering',3,8,25.89,10,0,0);

-- Orders
CREATE TABLE orders (
  order_id      INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  customer_id   INT,
  employee_id   INT,
  order_date    DATE,
  required_date DATE,
  shipped_date  DATE,
  shipper_id    INT,
  freight       DECIMAL(10,2) NOT NULL DEFAULT 0.00
);
INSERT INTO orders (customer_id, employee_id, order_date, required_date, shipped_date, shipper_id, freight) VALUES
  (1,5,'2025-07-04','2025-08-01','2025-07-16',3,32.38),
  (2,6,'2025-07-05','2025-08-16','2025-07-10',1,11.61),
  (3,4,'2025-07-08','2025-08-05','2025-07-12',2,65.83),
  (4,3,'2025-07-08','2025-08-05','2025-07-15',1,41.34),
  (5,4,'2025-07-09','2025-08-06','2025-07-11',2,51.30),
  (6,3,'2025-07-10','2025-08-07','2025-07-16',2,58.17),
  (7,5,'2025-07-11','2025-08-08','2025-07-23',2,22.98),
  (8,9,'2025-07-12','2025-08-09','2025-07-15',3,148.33),
  (9,3,'2025-07-15','2025-08-12','2025-07-17',2,13.97),
  (10,4,'2025-07-16','2025-08-13','2025-07-22',1,81.91),
  (11,1,'2025-07-17','2025-08-14','2025-07-23',3,140.51),
  (12,4,'2025-07-18','2025-08-15','2025-07-25',2,3.05),
  (13,6,'2025-07-19','2025-08-16','2025-07-29',1,55.09),
  (14,4,'2025-07-19','2025-08-16','2025-07-30',2,3.05),
  (15,8,'2025-07-22','2025-08-19','2025-07-25',3,48.29),
  (1,7,'2025-08-01','2025-08-29','2025-08-09',2,25.00),
  (3,2,'2025-08-05','2025-09-02','2025-08-12',1,33.75),
  (5,1,'2025-08-10','2025-09-07','2025-08-14',3,70.44),
  (7,4,'2025-08-15','2025-09-12','2025-08-20',2,12.88),
  (9,6,'2025-08-20','2025-09-17','2025-08-25',1,58.00),
  (2,3,'2025-09-01','2025-09-29','2025-09-05',3,45.20),
  (4,5,'2025-09-05','2025-10-03','2025-09-10',2,19.37),
  (6,8,'2025-09-10','2025-10-08','2025-09-15',1,22.90),
  (8,2,'2025-09-15','2025-10-13','2025-09-20',3,87.65),
  (10,7,'2025-09-20','2025-10-18','2025-09-26',2,56.00);

-- Order Details
CREATE TABLE order_details (
  order_id   INT NOT NULL,
  product_id INT NOT NULL,
  unit_price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  quantity   SMALLINT NOT NULL DEFAULT 1,
  discount   FLOAT NOT NULL DEFAULT 0.00,
  PRIMARY KEY (order_id, product_id)
);
INSERT INTO order_details (order_id, product_id, unit_price, quantity, discount) VALUES
  (1,11,14.00,12,0.00),(1,42,9.80,10,0.00),(1,72,34.80,5,0.00),
  (2,14,18.60,9,0.00),(2,51,42.40,40,0.00),
  (3,41,7.70,10,0.00),(3,51,42.40,35,0.15),(3,65,16.80,15,0.15),
  (4,22,16.80,6,0.05),(4,57,15.60,15,0.05),
  (5,65,16.80,20,0.00),
  (6,41,7.70,16,0.05),
  (7,39,14.40,6,0.00),(7,79,13.90,15,0.00),
  (8,22,16.80,8,0.10),(8,11,14.00,24,0.00),(8,30,20.70,6,0.00),
  (9,1,18.00,25,0.00),(9,3,10.00,12,0.00),
  (10,31,10.00,8,0.00),(10,55,19.20,35,0.20),(10,60,34.00,15,0.20),
  (11,6,25.00,12,0.05),(11,19,7.30,18,0.05),
  (12,28,36.40,30,0.00),
  (13,4,22.00,3,0.00),(13,20,81.00,10,0.00),
  (14,7,30.00,5,0.00),(14,13,4.80,14,0.00),
  (15,2,19.00,9,0.15),(15,10,31.00,50,0.15),
  (16,1,18.00,20,0.00),(16,14,23.25,12,0.10),
  (17,25,14.00,6,0.00),(17,26,31.23,10,0.00),
  (18,20,81.00,5,0.00),(18,22,16.80,18,0.10),
  (19,11,21.00,24,0.00),
  (20,3,10.00,30,0.05),
  (21,6,25.00,8,0.00),(21,12,38.00,15,0.05),
  (22,18,62.50,25,0.00),
  (23,16,17.45,12,0.00),(23,27,43.90,4,0.00),
  (24,2,19.00,10,0.00),(24,4,22.00,30,0.10),
  (25,5,21.35,20,0.00),(25,8,40.00,15,0.00);

SET FOREIGN_KEY_CHECKS = 1;
SELECT 'Northwind import complete' AS status;
