import { MigrationInterface, QueryRunner } from "typeorm";

export class InitialSchema1798416000000 implements MigrationInterface {
    name = 'InitialSchema1798416000000'

    public async up(queryRunner: QueryRunner): Promise<void> {
        await queryRunner.query(`CREATE TABLE "admins" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "username" character varying(50) NOT NULL, "full_name" character varying(100) NOT NULL, "note" text, "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "UQ_4ba6d0c734d53f8e1b2e24b6c56" UNIQUE ("username"), CONSTRAINT "PK_e3b38270c97a854c48d2e80874e" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE TABLE "super_managers" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "username" character varying(50) NOT NULL, "full_name" character varying(100) NOT NULL, "password" text, "phone" character varying(20), "email" character varying(100), "note" text, "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "UQ_6f6f8f21d28505e35f96b8e0467" UNIQUE ("username"), CONSTRAINT "PK_9936655c26974ae0c591ff022a0" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_6f6f8f21d28505e35f96b8e046" ON "super_managers"  ("username") `);
        await queryRunner.query(`CREATE TYPE "public"."teachers_role_enum" AS ENUM('teacher', 'admin')`);
        await queryRunner.query(`CREATE TYPE "public"."teachers_status_enum" AS ENUM('active', 'inactive')`);
        await queryRunner.query(`CREATE TABLE "teachers" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "employee_code" character varying(20) NOT NULL, "name" character varying(100) NOT NULL, "embedding_path" character varying(255), "department" character varying(100), "created_by_manager_id" uuid, "role" "public"."teachers_role_enum" NOT NULL DEFAULT 'teacher', "status" "public"."teachers_status_enum" NOT NULL DEFAULT 'active', "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), "updated_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "PK_a8d4f83be3abe4c687b0a0093c8" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_1882c07aedb478aca672340c82" ON "teachers"  ("employee_code") `);
        await queryRunner.query(`CREATE TYPE "public"."transactions_type_enum" AS ENUM('borrow')`);
        await queryRunner.query(`CREATE TYPE "public"."transactions_status_enum" AS ENUM('active', 'completed', 'cancelled')`);
        await queryRunner.query(`CREATE TABLE "transactions" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "teacher_id" uuid NOT NULL, "lecture_hall_id" uuid NOT NULL, "type" "public"."transactions_type_enum" NOT NULL, "status" "public"."transactions_status_enum" NOT NULL DEFAULT 'active', "note" text, "client_tx_id" character varying(64), "return_client_tx_id" character varying(64), "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), "completed_at" TIMESTAMP WITH TIME ZONE, CONSTRAINT "PK_a219afd8dd77ed80f5a862f1db9" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_836141481f0a4e5b9a75975d75" ON "transactions"  ("client_tx_id") `);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_93b33a619aa0d1277d3971cedd" ON "transactions"  ("return_client_tx_id") `);
        await queryRunner.query(`CREATE INDEX "IDX_a631719f9642e7833d4f99be89" ON "transactions"  ("teacher_id", "status") `);
        await queryRunner.query(`CREATE TYPE "public"."transaction_items_item_status_enum" AS ENUM('borrowed', 'returned', 'damaged', 'lost', 'missing', 'wrong')`);
        await queryRunner.query(`CREATE TABLE "transaction_items" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "transaction_id" uuid NOT NULL, "equipment_id" uuid NOT NULL, "item_status" "public"."transaction_items_item_status_enum" NOT NULL, "scanned_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "PK_ff5a487ad820dccafd53bebf578" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE INDEX "IDX_5926425896b30c0d681fe879af" ON "transaction_items"  ("transaction_id") `);
        await queryRunner.query(`CREATE TYPE "public"."equipment_incidents_incident_type_enum" AS ENUM('damaged', 'lost', 'missing')`);
        await queryRunner.query(`CREATE TYPE "public"."equipment_incidents_status_enum" AS ENUM('open', 'resolved')`);
        await queryRunner.query(`CREATE TABLE "equipment_incidents" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "equipment_id" uuid NOT NULL, "transaction_id" uuid, "incident_type" "public"."equipment_incidents_incident_type_enum" NOT NULL, "status" "public"."equipment_incidents_status_enum" NOT NULL DEFAULT 'open', "reported_by" character varying(150) NOT NULL, "reported_at" TIMESTAMP WITH TIME ZONE NOT NULL, "reason" text, "resolved_at" TIMESTAMP WITH TIME ZONE, "resolved_note" text, "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "PK_80efb92ae346427b9e01fdc6af7" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE INDEX "IDX_a60dce570bd3c2af4e544758cf" ON "equipment_incidents"  ("status") `);
        await queryRunner.query(`CREATE INDEX "IDX_cb9af567dda540175e29f4034b" ON "equipment_incidents"  ("equipment_id", "reported_at") `);
        await queryRunner.query(`CREATE TYPE "public"."equipments_status_enum" AS ENUM('available', 'borrowed', 'damaged', 'maintenance', 'lost')`);
        await queryRunner.query(`CREATE TABLE "equipments" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "epc" character varying(64) NOT NULL, "name" character varying(100) NOT NULL, "type" character varying(50) NOT NULL, "room" character varying(50), "lecture_hall_id" uuid NOT NULL, "created_by_manager_id" uuid, "status" "public"."equipments_status_enum" NOT NULL DEFAULT 'available', "notes" text, "reported_by" character varying(150), "reported_at" TIMESTAMP WITH TIME ZONE, "report_reason" text, "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), "updated_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "PK_250348d5d9ae4946bcd634f3e61" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_3be60c31a76022183516c67835" ON "equipments"  ("epc") `);
        await queryRunner.query(`CREATE TABLE "lecture_halls" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "code" character varying(20) NOT NULL, "name" character varying(100) NOT NULL, "location" character varying(255), "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "PK_0cdce24bc7b2a87d57fd0c81870" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_c63cfc6ae88373c655ab6f6a38" ON "lecture_halls"  ("code") `);
        await queryRunner.query(`CREATE TYPE "public"."managers_status_enum" AS ENUM('active', 'inactive')`);
        await queryRunner.query(`CREATE TABLE "managers" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "manager_code" character varying(20) NOT NULL, "full_name" character varying(100) NOT NULL, "lecture_hall_id" uuid NOT NULL, "phone" character varying(20), "rfid_card_epc" character varying(64), "status" "public"."managers_status_enum" NOT NULL DEFAULT 'active', "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "UQ_762c85da09238edf8a64c3fc7ab" UNIQUE ("rfid_card_epc"), CONSTRAINT "PK_e70b8cc457276d9b4d82342a8ff" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_5b44a5ab5e2a56c8040e5ce1ed" ON "managers"  ("manager_code") `);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_762c85da09238edf8a64c3fc7a" ON "managers"  ("rfid_card_epc") `);
        await queryRunner.query(`ALTER TABLE "teachers" ADD CONSTRAINT "FK_d532a2d27b25438717ef990f7ab" FOREIGN KEY ("created_by_manager_id") REFERENCES "managers"("id") ON DELETE SET NULL ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "transactions" ADD CONSTRAINT "FK_98e19ea19ea1cb81df26d1448fa" FOREIGN KEY ("teacher_id") REFERENCES "teachers"("id") ON DELETE RESTRICT ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "transactions" ADD CONSTRAINT "FK_4978f69105a184f9f4f8f699f8a" FOREIGN KEY ("lecture_hall_id") REFERENCES "lecture_halls"("id") ON DELETE RESTRICT ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "transaction_items" ADD CONSTRAINT "FK_5926425896b30c0d681fe879af0" FOREIGN KEY ("transaction_id") REFERENCES "transactions"("id") ON DELETE CASCADE ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "transaction_items" ADD CONSTRAINT "FK_2b4f0896e67b66fcbacd3cdcc31" FOREIGN KEY ("equipment_id") REFERENCES "equipments"("id") ON DELETE RESTRICT ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "equipment_incidents" ADD CONSTRAINT "FK_2150a0666e91762e7f293f3677e" FOREIGN KEY ("equipment_id") REFERENCES "equipments"("id") ON DELETE CASCADE ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "equipment_incidents" ADD CONSTRAINT "FK_67f0023971e0af41e5743c7f358" FOREIGN KEY ("transaction_id") REFERENCES "transactions"("id") ON DELETE SET NULL ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "equipments" ADD CONSTRAINT "FK_849f0ae82696e678f2d72671e0d" FOREIGN KEY ("lecture_hall_id") REFERENCES "lecture_halls"("id") ON DELETE RESTRICT ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "equipments" ADD CONSTRAINT "FK_95ad4862838d2f5d9d426cee187" FOREIGN KEY ("created_by_manager_id") REFERENCES "managers"("id") ON DELETE SET NULL ON UPDATE NO ACTION`);
        await queryRunner.query(`ALTER TABLE "managers" ADD CONSTRAINT "FK_0e016f2bd3605700287a66cb6de" FOREIGN KEY ("lecture_hall_id") REFERENCES "lecture_halls"("id") ON DELETE RESTRICT ON UPDATE NO ACTION`);
    }

    public async down(queryRunner: QueryRunner): Promise<void> {
        await queryRunner.query(`ALTER TABLE "managers" DROP CONSTRAINT "FK_0e016f2bd3605700287a66cb6de"`);
        await queryRunner.query(`ALTER TABLE "equipments" DROP CONSTRAINT "FK_95ad4862838d2f5d9d426cee187"`);
        await queryRunner.query(`ALTER TABLE "equipments" DROP CONSTRAINT "FK_849f0ae82696e678f2d72671e0d"`);
        await queryRunner.query(`ALTER TABLE "equipment_incidents" DROP CONSTRAINT "FK_67f0023971e0af41e5743c7f358"`);
        await queryRunner.query(`ALTER TABLE "equipment_incidents" DROP CONSTRAINT "FK_2150a0666e91762e7f293f3677e"`);
        await queryRunner.query(`ALTER TABLE "transaction_items" DROP CONSTRAINT "FK_2b4f0896e67b66fcbacd3cdcc31"`);
        await queryRunner.query(`ALTER TABLE "transaction_items" DROP CONSTRAINT "FK_5926425896b30c0d681fe879af0"`);
        await queryRunner.query(`ALTER TABLE "transactions" DROP CONSTRAINT "FK_4978f69105a184f9f4f8f699f8a"`);
        await queryRunner.query(`ALTER TABLE "transactions" DROP CONSTRAINT "FK_98e19ea19ea1cb81df26d1448fa"`);
        await queryRunner.query(`ALTER TABLE "teachers" DROP CONSTRAINT "FK_d532a2d27b25438717ef990f7ab"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_762c85da09238edf8a64c3fc7a"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_5b44a5ab5e2a56c8040e5ce1ed"`);
        await queryRunner.query(`DROP TABLE "managers"`);
        await queryRunner.query(`DROP TYPE "public"."managers_status_enum"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_c63cfc6ae88373c655ab6f6a38"`);
        await queryRunner.query(`DROP TABLE "lecture_halls"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_3be60c31a76022183516c67835"`);
        await queryRunner.query(`DROP TABLE "equipments"`);
        await queryRunner.query(`DROP TYPE "public"."equipments_status_enum"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_cb9af567dda540175e29f4034b"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_a60dce570bd3c2af4e544758cf"`);
        await queryRunner.query(`DROP TABLE "equipment_incidents"`);
        await queryRunner.query(`DROP TYPE "public"."equipment_incidents_status_enum"`);
        await queryRunner.query(`DROP TYPE "public"."equipment_incidents_incident_type_enum"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_5926425896b30c0d681fe879af"`);
        await queryRunner.query(`DROP TABLE "transaction_items"`);
        await queryRunner.query(`DROP TYPE "public"."transaction_items_item_status_enum"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_a631719f9642e7833d4f99be89"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_93b33a619aa0d1277d3971cedd"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_836141481f0a4e5b9a75975d75"`);
        await queryRunner.query(`DROP TABLE "transactions"`);
        await queryRunner.query(`DROP TYPE "public"."transactions_status_enum"`);
        await queryRunner.query(`DROP TYPE "public"."transactions_type_enum"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_1882c07aedb478aca672340c82"`);
        await queryRunner.query(`DROP TABLE "teachers"`);
        await queryRunner.query(`DROP TYPE "public"."teachers_status_enum"`);
        await queryRunner.query(`DROP TYPE "public"."teachers_role_enum"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_6f6f8f21d28505e35f96b8e046"`);
        await queryRunner.query(`DROP TABLE "super_managers"`);
        await queryRunner.query(`DROP TABLE "admins"`);
    }

}
