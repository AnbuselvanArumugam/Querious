-- Northwind sample for DuckDB. Same data as northwind_mysql.sql, with explicit ids.

CREATE TABLE categories (
    category_id INTEGER,
    category_name VARCHAR,
    description VARCHAR
);
INSERT INTO categories VALUES
    (1, 'Beverages', 'Soft drinks, coffees, teas, beers, and ales'),
    (2, 'Condiments', 'Sweet and savory sauces, relishes, spreads'),
    (3, 'Confections', 'Desserts, candies, and sweet breads'),
    (4, 'Dairy Products', 'Cheeses'),
    (5, 'Grains/Cereals', 'Breads, crackers, pasta, and cereal'),
    (6, 'Meat/Poultry', 'Prepared meats'),
    (7, 'Produce', 'Dried fruit and bean curd'),
    (8, 'Seafood', 'Seaweed and fish');

CREATE TABLE suppliers (
    supplier_id INTEGER,
    company_name VARCHAR,
    contact_name VARCHAR,
    country VARCHAR,
    phone VARCHAR
);
INSERT INTO suppliers VALUES
    (1, 'Exotic Liquids', 'Charlotte Cooper', 'UK', '(171) 555-2222'),
    (2, 'New Orleans Cajun Delights', 'Shelley Burke', 'USA', '(100) 555-4822'),
    (3, 'Grandma Kellys Homestead', 'Regina Murphy', 'USA', '(313) 555-5735'),
    (4, 'Tokyo Traders', 'Yoshi Nagase', 'Japan', '(03) 3555-5011'),
    (5, 'Cooperativa de Quesos', 'Antonio del Valle', 'Spain', '(98) 598 76 54'),
    (6, 'Mayumis', 'Mayumi Ohno', 'Japan', '(06) 431-7877'),
    (7, 'Pavlova Ltd.', 'Ian Devling', 'Australia', '(03) 444-2343'),
    (8, 'Specialty Biscuits Ltd.', 'Peter Wilson', 'UK', '(161) 555-4448'),
    (9, 'PB Knackebrod AB', 'Lars Peterson', 'Sweden', '031-987 65 43'),
    (10, 'Refrescos Americanas', 'Carlos Diaz', 'Brazil', '(11) 555 4640');

CREATE TABLE customers (
    customer_id INTEGER,
    company_name VARCHAR,
    contact_name VARCHAR,
    contact_title VARCHAR,
    city VARCHAR,
    country VARCHAR,
    phone VARCHAR
);
INSERT INTO customers VALUES
    (1, 'Alfreds Futterkiste', 'Maria Anders', 'Sales Representative', 'Berlin', 'Germany', '030-0074321'),
    (2, 'Ana Trujillo Emparedados', 'Ana Trujillo', 'Owner', 'Mexico D.F.', 'Mexico', '(5) 555-4729'),
    (3, 'Antonio Moreno Taqueria', 'Antonio Moreno', 'Owner', 'Mexico D.F.', 'Mexico', '(5) 555-3932'),
    (4, 'Around the Horn', 'Thomas Hardy', 'Sales Representative', 'London', 'UK', '(171) 555-7788'),
    (5, 'Berglunds snabbkop', 'Christina Berglund', 'Order Administrator', 'Lulea', 'Sweden', '0921-12 34 65'),
    (6, 'Blauer See Delikatessen', 'Hanna Moos', 'Sales Representative', 'Mannheim', 'Germany', '0621-08460'),
    (7, 'Blondel pere et fils', 'Frederique Citeaux', 'Marketing Manager', 'Strasbourg', 'France', '88.60.15.31'),
    (8, 'Bolido Comidas preparadas', 'Martin Sommer', 'Owner', 'Madrid', 'Spain', '(91) 555 22 82'),
    (9, 'Bon app', 'Laurence Lebihan', 'Owner', 'Marseille', 'France', '91.24.45.40'),
    (10, 'Bottom-Dollar Markets', 'Elizabeth Lincoln', 'Accounting Manager', 'Tsawassen', 'Canada', '(604) 555-4729'),
    (11, 'Bs Beverages', 'Victoria Ashworth', 'Sales Representative', 'London', 'UK', '(171) 555-1212'),
    (12, 'Cactus Comidas para llevar', 'Patricio Simpson', 'Sales Agent', 'Buenos Aires', 'Argentina', '(1) 135-5555'),
    (13, 'Centro comercial Moctezuma', 'Francisco Chang', 'Marketing Manager', 'Mexico D.F.', 'Mexico', '(5) 555-3392'),
    (14, 'Chop-suey Chinese', 'Yang Wang', 'Owner', 'Bern', 'Switzerland', '0452-076545'),
    (15, 'Comercio Mineiro', 'Pedro Afonso', 'Sales Associate', 'Sao Paulo', 'Brazil', '(11) 555-7647'),
    (16, 'Consolidated Holdings', 'Elizabeth Brown', 'Sales Representative', 'London', 'UK', '(171) 555-2282'),
    (17, 'Drachenblut Delikatessen', 'Sven Ottlieb', 'Order Administrator', 'Aachen', 'Germany', '0241-039123'),
    (18, 'Du monde entier', 'Janine Labrune', 'Owner', 'Nantes', 'France', '40.67.88.88'),
    (19, 'Eastern Connection', 'Ann Devon', 'Sales Agent', 'London', 'UK', '(171) 555-0297'),
    (20, 'Ernst Handel', 'Roland Mendel', 'Sales Manager', 'Graz', 'Austria', '7675-3425'),
    (21, 'Familia Arquibaldo', 'Aria Cruz', 'Marketing Assistant', 'Sao Paulo', 'Brazil', '(11) 555-9857'),
    (22, 'FISSA Fabrica Inter.', 'Diego Roel', 'Accounting Manager', 'Madrid', 'Spain', '(91) 555 94 44'),
    (23, 'Folies gourmandes', 'Martine Rance', 'Assistant Sales Agent', 'Lille', 'France', '20.16.10.16'),
    (24, 'Folk och fa HB', 'Maria Larsson', 'Owner', 'Bracke', 'Sweden', '0695-34 67 21'),
    (25, 'Frankenversand', 'Peter Franken', 'Marketing Manager', 'Munich', 'Germany', '089-0877310'),
    (26, 'France restauration', 'Carine Schmitt', 'Marketing Manager', 'Nantes', 'France', '40.32.21.21'),
    (27, 'Franchi S.p.A.', 'Paolo Accorti', 'Sales Representative', 'Torino', 'Italy', '011-4988260'),
    (28, 'Furia Bacalhau e Frutos do Mar', 'Lino Rodriguez', 'Sales Manager', 'Lisboa', 'Portugal', '(1) 354-2534'),
    (29, 'Galeria del gastronomo', 'Eduardo Saavedra', 'Marketing Manager', 'Barcelona', 'Spain', '(93) 203 4560'),
    (30, 'Godos Cocina Tipica', 'Jose Pedro Freyre', 'Sales Manager', 'Sevilla', 'Spain', '(95) 555 82 82');

CREATE TABLE employees (
    employee_id INTEGER,
    last_name VARCHAR,
    first_name VARCHAR,
    title VARCHAR,
    hire_date DATE,
    city VARCHAR,
    country VARCHAR
);
INSERT INTO employees VALUES
    (1, 'Davolio', 'Nancy', 'Sales Representative', '2022-05-01', 'Seattle', 'USA'),
    (2, 'Fuller', 'Andrew', 'Vice President Sales', '2022-08-14', 'Tacoma', 'USA'),
    (3, 'Leverling', 'Janet', 'Sales Representative', '2022-04-01', 'Kirkland', 'USA'),
    (4, 'Peacock', 'Margaret', 'Sales Representative', '2021-05-03', 'Redmond', 'USA'),
    (5, 'Buchanan', 'Steven', 'Sales Manager', '2023-10-17', 'London', 'UK'),
    (6, 'Suyama', 'Michael', 'Sales Representative', '2023-10-17', 'London', 'UK'),
    (7, 'King', 'Robert', 'Sales Representative', '2024-01-02', 'London', 'UK'),
    (8, 'Callahan', 'Laura', 'Inside Sales Coordinator', '2024-03-05', 'Seattle', 'USA'),
    (9, 'Dodsworth', 'Anne', 'Sales Representative', '2024-11-15', 'London', 'UK');

CREATE TABLE shippers (
    shipper_id INTEGER,
    company_name VARCHAR,
    phone VARCHAR
);
INSERT INTO shippers VALUES
    (1, 'Speedy Express', '(503) 555-9831'),
    (2, 'United Package', '(503) 555-3199'),
    (3, 'Federal Shipping', '(503) 555-9931');

CREATE TABLE products (
    product_id INTEGER,
    product_name VARCHAR,
    supplier_id INTEGER,
    category_id INTEGER,
    unit_price DECIMAL(10,2),
    units_in_stock INTEGER,
    units_on_order INTEGER,
    discontinued BOOLEAN
);
INSERT INTO products VALUES
    (1, 'Chai', 1, 1, 18.00, 39, 0, false),
    (2, 'Chang', 1, 1, 19.00, 17, 40, false),
    (3, 'Aniseed Syrup', 1, 2, 10.00, 13, 70, false),
    (4, 'Chef Antons Cajun Seasoning', 2, 2, 22.00, 53, 0, false),
    (5, 'Chef Antons Gumbo Mix', 2, 2, 21.35, 0, 0, true),
    (6, 'Grandmas Boysenberry Spread', 3, 2, 25.00, 120, 0, false),
    (7, 'Uncle Bobs Organic Pears', 3, 7, 30.00, 15, 0, false),
    (8, 'Northwoods Cranberry Sauce', 3, 2, 40.00, 6, 0, false),
    (9, 'Mishi Kobe Niku', 4, 6, 97.00, 29, 0, true),
    (10, 'Ikura', 4, 8, 31.00, 31, 0, false),
    (11, 'Queso Cabrales', 5, 4, 21.00, 22, 30, false),
    (12, 'Queso Manchego La Pastora', 5, 4, 38.00, 86, 0, false),
    (13, 'Konbu', 6, 8, 6.00, 24, 0, false),
    (14, 'Tofu', 6, 7, 23.25, 35, 0, false),
    (15, 'Genen Shouyu', 6, 2, 15.50, 39, 0, false),
    (16, 'Pavlova', 7, 3, 17.45, 29, 0, false),
    (17, 'Alice Mutton', 7, 6, 39.00, 0, 0, true),
    (18, 'Carnarvon Tigers', 7, 8, 62.50, 42, 0, false),
    (19, 'Teatime Chocolate Biscuits', 8, 3, 9.20, 25, 0, false),
    (20, 'Sir Rodneys Marmalade', 8, 3, 81.00, 40, 0, false),
    (21, 'Sir Rodneys Scones', 8, 3, 10.00, 3, 40, false),
    (22, 'Gustaf Knackebrod', 9, 5, 21.00, 104, 0, false),
    (23, 'Tunnbrod', 9, 5, 9.00, 61, 0, false),
    (24, 'Guarana Fantastica', 10, 1, 4.50, 20, 0, true),
    (25, 'NuNuCa Nuss-Nougat-Creme', 10, 3, 14.00, 76, 0, false),
    (26, 'Gumbar Gummibarchen', 10, 3, 31.23, 15, 0, false),
    (27, 'Schoggi Schokolade', 10, 3, 43.90, 49, 0, false),
    (28, 'Rossle Sauerkraut', 1, 7, 45.60, 26, 0, true),
    (29, 'Thuringer Rostbratwurst', 2, 6, 123.79, 0, 0, true),
    (30, 'Nord-Ost Matjeshering', 3, 8, 25.89, 10, 0, false);

CREATE TABLE orders (
    order_id INTEGER,
    customer_id INTEGER,
    employee_id INTEGER,
    order_date DATE,
    required_date DATE,
    shipped_date DATE,
    shipper_id INTEGER,
    freight DECIMAL(10,2)
);
INSERT INTO orders VALUES
    (1, 1, 5, '2025-07-04', '2025-08-01', '2025-07-16', 3, 32.38),
    (2, 2, 6, '2025-07-05', '2025-08-16', '2025-07-10', 1, 11.61),
    (3, 3, 4, '2025-07-08', '2025-08-05', '2025-07-12', 2, 65.83),
    (4, 4, 3, '2025-07-08', '2025-08-05', '2025-07-15', 1, 41.34),
    (5, 5, 4, '2025-07-09', '2025-08-06', '2025-07-11', 2, 51.30),
    (6, 6, 3, '2025-07-10', '2025-08-07', '2025-07-16', 2, 58.17),
    (7, 7, 5, '2025-07-11', '2025-08-08', '2025-07-23', 2, 22.98),
    (8, 8, 9, '2025-07-12', '2025-08-09', '2025-07-15', 3, 148.33),
    (9, 9, 3, '2025-07-15', '2025-08-12', '2025-07-17', 2, 13.97),
    (10, 10, 4, '2025-07-16', '2025-08-13', '2025-07-22', 1, 81.91),
    (11, 11, 1, '2025-07-17', '2025-08-14', '2025-07-23', 3, 140.51),
    (12, 12, 4, '2025-07-18', '2025-08-15', '2025-07-25', 2, 3.05),
    (13, 13, 6, '2025-07-19', '2025-08-16', '2025-07-29', 1, 55.09),
    (14, 14, 4, '2025-07-19', '2025-08-16', '2025-07-30', 2, 3.05),
    (15, 15, 8, '2025-07-22', '2025-08-19', '2025-07-25', 3, 48.29),
    (16, 1, 7, '2025-08-01', '2025-08-29', '2025-08-09', 2, 25.00),
    (17, 3, 2, '2025-08-05', '2025-09-02', '2025-08-12', 1, 33.75),
    (18, 5, 1, '2025-08-10', '2025-09-07', '2025-08-14', 3, 70.44),
    (19, 7, 4, '2025-08-15', '2025-09-12', '2025-08-20', 2, 12.88),
    (20, 9, 6, '2025-08-20', '2025-09-17', '2025-08-25', 1, 58.00),
    (21, 2, 3, '2025-09-01', '2025-09-29', '2025-09-05', 3, 45.20),
    (22, 4, 5, '2025-09-05', '2025-10-03', '2025-09-10', 2, 19.37),
    (23, 6, 8, '2025-09-10', '2025-10-08', '2025-09-15', 1, 22.90),
    (24, 8, 2, '2025-09-15', '2025-10-13', '2025-09-20', 3, 87.65),
    (25, 10, 7, '2025-09-20', '2025-10-18', '2025-09-26', 2, 56.00);

CREATE TABLE order_details (
    order_id INTEGER,
    product_id INTEGER,
    unit_price DECIMAL(10,2),
    quantity SMALLINT,
    discount DECIMAL(4,2)
);
INSERT INTO order_details VALUES
    (1, 11, 14.00, 12, 0.00),
    (1, 42, 9.80, 10, 0.00),
    (1, 72, 34.80, 5, 0.00),
    (2, 14, 18.60, 9, 0.00),
    (2, 51, 42.40, 40, 0.00),
    (3, 41, 7.70, 10, 0.00),
    (3, 51, 42.40, 35, 0.15),
    (3, 65, 16.80, 15, 0.15),
    (4, 22, 16.80, 6, 0.05),
    (4, 57, 15.60, 15, 0.05),
    (5, 65, 16.80, 20, 0.00),
    (6, 41, 7.70, 16, 0.05),
    (7, 39, 14.40, 6, 0.00),
    (7, 79, 13.90, 15, 0.00),
    (8, 11, 14.00, 24, 0.00),
    (8, 22, 16.80, 8, 0.10),
    (8, 30, 20.70, 6, 0.00),
    (9, 1, 18.00, 25, 0.00),
    (9, 3, 10.00, 12, 0.00),
    (10, 31, 10.00, 8, 0.00),
    (10, 55, 19.20, 35, 0.20),
    (10, 60, 34.00, 15, 0.20),
    (11, 6, 25.00, 12, 0.05),
    (11, 19, 7.30, 18, 0.05),
    (12, 28, 36.40, 30, 0.00),
    (13, 4, 22.00, 3, 0.00),
    (13, 20, 81.00, 10, 0.00),
    (14, 7, 30.00, 5, 0.00),
    (14, 13, 4.80, 14, 0.00),
    (15, 2, 19.00, 9, 0.15),
    (15, 10, 31.00, 50, 0.15),
    (16, 1, 18.00, 20, 0.00),
    (16, 14, 23.25, 12, 0.10),
    (17, 25, 14.00, 6, 0.00),
    (17, 26, 31.23, 10, 0.00),
    (18, 20, 81.00, 5, 0.00),
    (18, 22, 16.80, 18, 0.10),
    (19, 11, 21.00, 24, 0.00),
    (20, 3, 10.00, 30, 0.05),
    (21, 6, 25.00, 8, 0.00),
    (21, 12, 38.00, 15, 0.05),
    (22, 18, 62.50, 25, 0.00),
    (23, 16, 17.45, 12, 0.00),
    (23, 27, 43.90, 4, 0.00),
    (24, 2, 19.00, 10, 0.00),
    (24, 4, 22.00, 30, 0.10),
    (25, 5, 21.35, 20, 0.00),
    (25, 8, 40.00, 15, 0.00);
