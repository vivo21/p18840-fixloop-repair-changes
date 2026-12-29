BEGIN TRANSACTION;
CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL, 
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
INSERT INTO "alembic_version" VALUES('0001_fixloop_v1');
CREATE TABLE customers (
	id INTEGER NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	member_tier VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "customers" VALUES(1,'陈雨桐','regular');
INSERT INTO "customers" VALUES(2,'李承泽','silver');
INSERT INTO "customers" VALUES(3,'周知夏','gold');
INSERT INTO "customers" VALUES(4,'吴柏舟','regular');
INSERT INTO "customers" VALUES(5,'沈星遥','silver');
CREATE TABLE order_parts (
	id INTEGER NOT NULL, 
	order_id INTEGER NOT NULL, 
	part_id INTEGER NOT NULL, 
	qty INTEGER NOT NULL, 
	added_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_order_parts_order_part UNIQUE (order_id, part_id), 
	FOREIGN KEY(order_id) REFERENCES work_orders (id), 
	FOREIGN KEY(part_id) REFERENCES parts (id)
);
INSERT INTO "order_parts" VALUES(1,1,1,2,'2026-12-15 02:00:00.000000');
INSERT INTO "order_parts" VALUES(2,1,3,1,'2026-12-15 02:00:00.000000');
INSERT INTO "order_parts" VALUES(3,2,2,1,'2026-12-14 06:30:00.000000');
INSERT INTO "order_parts" VALUES(4,3,5,1,'2026-12-13 08:00:00.000000');
INSERT INTO "order_parts" VALUES(5,4,2,1,'2026-12-14 01:15:00.000000');
INSERT INTO "order_parts" VALUES(6,6,8,2,'2026-12-12 09:20:00.000000');
INSERT INTO "order_parts" VALUES(7,7,3,1,'2026-12-12 02:10:00.000000');
INSERT INTO "order_parts" VALUES(8,7,7,1,'2026-12-12 02:10:00.000000');
INSERT INTO "order_parts" VALUES(9,8,4,1,'2026-12-11 07:45:00.000000');
INSERT INTO "order_parts" VALUES(10,8,1,1,'2026-12-11 07:45:00.000000');
INSERT INTO "order_parts" VALUES(11,9,6,1,'2026-12-11 01:30:00.000000');
INSERT INTO "order_parts" VALUES(12,10,2,2,'2026-12-10 02:00:00.000000');
INSERT INTO "order_parts" VALUES(13,11,3,1,'2026-12-09 01:00:00.000000');
INSERT INTO "order_parts" VALUES(14,11,1,1,'2026-12-09 01:00:00.000000');
INSERT INTO "order_parts" VALUES(15,12,8,1,'2026-12-08 03:00:00.000000');
INSERT INTO "order_parts" VALUES(16,13,5,1,'2026-12-10 05:00:00.000000');
INSERT INTO "order_parts" VALUES(17,15,4,1,'2026-12-15 03:30:00.000000');
INSERT INTO "order_parts" VALUES(18,15,6,1,'2026-12-15 03:30:00.000000');
INSERT INTO "order_parts" VALUES(19,16,5,1,'2026-12-12 05:00:00.000000');
INSERT INTO "order_parts" VALUES(20,16,2,1,'2026-12-12 05:00:00.000000');
CREATE TABLE parts (
	id INTEGER NOT NULL, 
	sku VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	unit_price_cents INTEGER NOT NULL, 
	stock_qty INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (sku)
);
INSERT INTO "parts" VALUES(1,'FLT-001','空调滤网',3800,20);
INSERT INTO "parts" VALUES(2,'CAP-002','启动电容',5600,6);
INSERT INTO "parts" VALUES(3,'BRD-003','控制主板',26800,3);
INSERT INTO "parts" VALUES(4,'DRM-004','排水电机',12400,5);
INSERT INTO "parts" VALUES(5,'SEAL-005','门封条',8900,8);
INSERT INTO "parts" VALUES(6,'HEAT-006','加热管',7600,4);
INSERT INTO "parts" VALUES(7,'FAN-007','风扇电机',15900,2);
INSERT INTO "parts" VALUES(8,'VALVE-008','进水阀',4300,10);
CREATE TABLE technicians (
	id INTEGER NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	level VARCHAR(20) NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "technicians" VALUES(1,'赵师傅','junior',1);
INSERT INTO "technicians" VALUES(2,'钱师傅','senior',1);
INSERT INTO "technicians" VALUES(3,'孙师傅','expert',1);
INSERT INTO "technicians" VALUES(4,'李师傅','junior',0);
CREATE TABLE work_orders (
	id INTEGER NOT NULL, 
	code VARCHAR(20) NOT NULL, 
	customer_id INTEGER NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	appliance VARCHAR(120) NOT NULL, 
	priority INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	technician_id INTEGER, 
	scheduled_at DATETIME, 
	labor_minutes INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	completed_at DATETIME, 
	cancelled_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (code), 
	FOREIGN KEY(customer_id) REFERENCES customers (id), 
	FOREIGN KEY(technician_id) REFERENCES technicians (id)
);
INSERT INTO "work_orders" VALUES(1,'WO-1001',1,'空调不制冷，出风有异味','空调',2,'open',NULL,NULL,0,1,'2026-12-15 02:00:00.000000','2026-12-15 02:00:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(2,'WO-1002',2,'洗衣机脱水时剧烈震动','洗衣机',1,'open',NULL,NULL,0,1,'2026-12-14 06:30:00.000000','2026-12-14 06:30:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(3,'WO-1003',3,'冰箱门封条老化不密封','冰箱',3,'open',NULL,NULL,0,1,'2026-12-13 08:00:00.000000','2026-12-13 08:00:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(4,'WO-1004',4,'燃气灶点火失效','燃气灶',1,'assigned',2,NULL,0,1,'2026-12-14 01:15:00.000000','2026-12-14 01:15:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(5,'WO-1005',5,'油烟机噪音变大','油烟机',2,'assigned',1,NULL,30,1,'2026-12-13 03:00:00.000000','2026-12-13 03:00:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(6,'WO-1006',1,'热水器出水忽冷忽热','热水器',3,'assigned',3,NULL,45,1,'2026-12-12 09:20:00.000000','2026-12-12 09:20:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(7,'WO-1007',2,'洗碗机无法启动','洗碗机',1,'in_progress',3,NULL,60,1,'2026-12-12 02:10:00.000000','2026-12-12 02:10:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(8,'WO-1008',3,'滚筒洗衣机排水缓慢','洗衣机',2,'in_progress',2,NULL,90,1,'2026-12-11 07:45:00.000000','2026-12-11 07:45:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(9,'WO-1009',4,'电热水器加热缓慢','电热水器',3,'in_progress',1,NULL,120,1,'2026-12-11 01:30:00.000000','2026-12-11 01:30:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(10,'WO-1010',2,'微波炉按键无反应','微波炉',2,'completed',2,NULL,60,1,'2026-12-10 02:00:00.000000','2026-12-10 02:00:00.000000','2026-12-10 08:00:00.000000',NULL);
INSERT INTO "work_orders" VALUES(11,'WO-1011',3,'空调开机跳闸','空调',1,'completed',3,NULL,45,1,'2026-12-09 01:00:00.000000','2026-12-09 01:00:00.000000','2026-12-09 05:30:00.000000',NULL);
INSERT INTO "work_orders" VALUES(12,'WO-1012',1,'净水器出水变小','净水器',3,'completed',1,NULL,30,1,'2026-12-08 03:00:00.000000','2026-12-08 03:00:00.000000','2026-12-08 09:00:00.000000',NULL);
INSERT INTO "work_orders" VALUES(13,'WO-1013',5,'冰箱冷藏室结冰','冰箱',2,'cancelled',NULL,NULL,0,1,'2026-12-10 05:00:00.000000','2026-12-10 05:00:00.000000',NULL,'2026-12-10 06:00:00.000000');
INSERT INTO "work_orders" VALUES(14,'WO-1014',1,'烤箱定时功能异常','烤箱',3,'cancelled',1,NULL,15,1,'2026-12-09 08:00:00.000000','2026-12-09 08:00:00.000000',NULL,'2026-12-09 08:30:00.000000');
INSERT INTO "work_orders" VALUES(15,'WO-1015',4,'空调外机不转','空调',2,'open',NULL,NULL,0,1,'2026-12-15 03:30:00.000000','2026-12-15 03:30:00.000000',NULL,NULL);
INSERT INTO "work_orders" VALUES(16,'WO-1016',5,'洗衣机进水不止','洗衣机',2,'in_progress',2,NULL,75,1,'2026-12-12 05:00:00.000000','2026-12-12 05:00:00.000000',NULL,NULL);
CREATE INDEX ix_work_orders_status ON work_orders (status);
CREATE INDEX ix_work_orders_priority ON work_orders (priority);
CREATE INDEX ix_work_orders_created_at ON work_orders (created_at);
CREATE INDEX ix_order_parts_order_id ON order_parts (order_id);
CREATE INDEX ix_order_parts_part_id ON order_parts (part_id);
COMMIT;
