import {
  Entity,
  PrimaryGeneratedColumn,
  Column,
  CreateDateColumn,
  ManyToOne,
  OneToMany,
  JoinColumn,
  Index,
  type Relation,
} from 'typeorm';
import { LectureHall } from '../lecture-halls/lecture-hall.entity.js';
import { Teacher } from '../teachers/teacher.entity.js';
import { Equipment } from '../equipments/equipment.entity.js';

export enum ManagerStatus {
  ACTIVE = 'active',
  INACTIVE = 'inactive',
}

/**
 * Thực thể Cán bộ Quản lý (Manager).
 * Trụ cột nghiệp vụ: Mỗi cán bộ ở 1 giảng đường cụ thể.
 * Chịu trách nhiệm thêm nhân sự (giáo viên) và thêm thiết bị vào giảng đường của mình.
 */
@Entity('managers')
export class Manager {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @Index({ unique: true })
  @Column({ name: 'manager_code', type: 'varchar', length: 20 })
  managerCode: string; // 'CB001', 'CB002'

  @Column({ name: 'full_name', type: 'varchar', length: 100 })
  fullName: string;

  @Column({ name: 'lecture_hall_id', type: 'uuid' })
  lectureHallId: string;

  @ManyToOne(() => LectureHall, (hall) => hall.managers, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'lecture_hall_id' })
  lectureHall: Relation<LectureHall>;

  @Column({ type: 'varchar', length: 20, nullable: true })
  phone: string | null;

  /** Mã thẻ RFID Master Key dùng để xác thực nhanh trên Kiosk (Manager Mode) */
  @Index({ unique: true })
  @Column({ name: 'rfid_card_epc', type: 'varchar', length: 64, nullable: true, unique: true })
  rfidCardEpc: string | null;

  @Column({ type: 'enum', enum: ManagerStatus, default: ManagerStatus.ACTIVE })
  status: ManagerStatus;

  @CreateDateColumn({ name: 'created_at', type: 'timestamptz' })
  createdAt: Date;

  @OneToMany(() => Teacher, (teacher) => teacher.createdByManager)
  createdTeachers: Relation<Teacher[]>;

  @OneToMany(() => Equipment, (equipment) => equipment.createdByManager)
  createdEquipments: Relation<Equipment[]>;
}

