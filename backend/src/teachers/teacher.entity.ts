import {
  Entity,
  PrimaryGeneratedColumn,
  Column,
  CreateDateColumn,
  OneToMany,
  ManyToOne,
  JoinColumn,
  Index,
  type Relation,
} from 'typeorm';
import { Transaction } from '../transactions/transaction.entity.js';
import { Manager } from '../managers/manager.entity.js';

export enum TeacherRole {
  TEACHER = 'teacher',
  ADMIN = 'admin',
}

export enum TeacherStatus {
  ACTIVE = 'active',
  INACTIVE = 'inactive',
}

@Entity('teachers')
export class Teacher {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @Index({ unique: true })
  @Column({ name: 'employee_code', type: 'varchar', length: 20 })
  employeeCode: string;

  @Column({ type: 'varchar', length: 100 })
  name: string;

  /**
   * Đường dẫn tới file .npy chứa face embedding trên disk.
   * Nullable nếu giáo viên chưa được enroll khuôn mặt.
   */
  @Column({ name: 'embedding_path', type: 'varchar', length: 255, nullable: true })
  embeddingPath: string | null;

  @Column({ type: 'varchar', length: 100, nullable: true })
  department: string | null;

  /** Cán bộ quản lý nào thêm giáo viên này vào hệ thống */
  @Column({ name: 'created_by_manager_id', type: 'uuid', nullable: true })
  createdByManagerId: string | null;

  @ManyToOne(() => Manager, (manager) => manager.createdTeachers, { onDelete: 'SET NULL', nullable: true })
  @JoinColumn({ name: 'created_by_manager_id' })
  createdByManager: Relation<Manager> | null;

  @Column({ type: 'enum', enum: TeacherRole, default: TeacherRole.TEACHER })
  role: TeacherRole;

  @Column({ type: 'enum', enum: TeacherStatus, default: TeacherStatus.ACTIVE })
  status: TeacherStatus;

  @CreateDateColumn({ name: 'created_at', type: 'timestamptz' })
  createdAt: Date;

  @Column({ name: 'updated_at', type: 'timestamptz', default: () => 'CURRENT_TIMESTAMP' })
  updatedAt: Date;

  @OneToMany(() => Transaction, (transaction) => transaction.teacher)
  transactions: Relation<Transaction[]>;
}
