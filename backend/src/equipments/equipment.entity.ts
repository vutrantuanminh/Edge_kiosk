import {
  Entity,
  PrimaryGeneratedColumn,
  Column,
  CreateDateColumn,
  UpdateDateColumn,
  OneToMany,
  ManyToOne,
  JoinColumn,
  Index,
  type Relation,
} from 'typeorm';
import { TransactionItem } from '../transactions/transaction-item.entity.js';
import { LectureHall } from '../lecture-halls/lecture-hall.entity.js';
import { Manager } from '../managers/manager.entity.js';
import { EquipmentIncident } from './equipment-incident.entity.js';

export enum EquipmentStatus {
  AVAILABLE = 'available',
  BORROWED = 'borrowed',
  DAMAGED = 'damaged',
  MAINTENANCE = 'maintenance',
  LOST = 'lost',
}

@Entity('equipments')
export class Equipment {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  /**
   * RFID EPC — định danh vật lý duy nhất của thiết bị.
   * Hot path: được query mỗi lần RFID scan.
   */
  @Index({ unique: true })
  @Column({ type: 'varchar', length: 64 })
  epc: string;

  @Column({ type: 'varchar', length: 100 })
  name: string;

  /** Nhóm thiết bị: "Microphone", "HDMI", "Remote", "Adapter"... */
  @Column({ type: 'varchar', length: 50 })
  type: string;

  /** Phòng cố định của thiết bị (VD: "101", "102"...). Nếu null thì là thiết bị dùng chung cả tòa nhà (như Remote/Điều khiển) */
  @Column({ type: 'varchar', length: 50, nullable: true })
  room: string | null;

  /** Giảng đường lưu trữ cố định thiết bị này */
  @Column({ name: 'lecture_hall_id', type: 'uuid' })
  lectureHallId: string;

  @ManyToOne(() => LectureHall, (hall) => hall.equipments, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'lecture_hall_id' })
  lectureHall: Relation<LectureHall>;

  /** Cán bộ quản lý nào nhập/thêm thiết bị này vào kho */
  @Column({ name: 'created_by_manager_id', type: 'uuid', nullable: true })
  createdByManagerId: string | null;

  @ManyToOne(() => Manager, (manager) => manager.createdEquipments, { onDelete: 'SET NULL', nullable: true })
  @JoinColumn({ name: 'created_by_manager_id' })
  createdByManager: Relation<Manager> | null;

  @Column({ type: 'enum', enum: EquipmentStatus, default: EquipmentStatus.AVAILABLE })
  status: EquipmentStatus;

  /** Ghi chú tự do — tình trạng thực tế, số serial... */
  @Column({ type: 'text', nullable: true })
  notes: string | null;

  /** Thông tin báo cáo sự cố (hỏng / mất) từ Kiosk */
  @Column({ name: 'reported_by', type: 'varchar', length: 150, nullable: true })
  reportedBy: string | null;

  @Column({ name: 'reported_at', type: 'timestamptz', nullable: true })
  reportedAt: Date | null;

  @Column({ name: 'report_reason', type: 'text', nullable: true })
  reportReason: string | null;

  @CreateDateColumn({ name: 'created_at', type: 'timestamptz' })
  createdAt: Date;

  @UpdateDateColumn({ name: 'updated_at', type: 'timestamptz' })
  updatedAt: Date;

  @OneToMany(() => TransactionItem, (item) => item.equipment)
  transactionItems: Relation<TransactionItem[]>;

  @OneToMany(() => EquipmentIncident, (inc) => inc.equipment)
  incidents: Relation<EquipmentIncident[]>;
}
