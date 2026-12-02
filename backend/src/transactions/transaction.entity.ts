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
import { Teacher } from '../teachers/teacher.entity.js';
import { TransactionItem } from './transaction-item.entity.js';
import { LectureHall } from '../lecture-halls/lecture-hall.entity.js';

export enum TransactionType {
  BORROW = 'borrow',
  RETURN = 'return',
}

export enum TransactionStatus {
  ACTIVE = 'active',
  COMPLETED = 'completed',
  CANCELLED = 'cancelled',
}

@Entity('transactions')
@Index(['teacherId', 'status']) // tìm transaction active của giáo viên
export class Transaction {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @Column({ name: 'teacher_id', type: 'uuid' })
  teacherId: string;

  @ManyToOne(() => Teacher, (teacher) => teacher.transactions, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'teacher_id' })
  teacher: Relation<Teacher>;

  @Column({ name: 'lecture_hall_id', type: 'uuid' })
  lectureHallId: string;

  @ManyToOne(() => LectureHall, (hall) => hall.transactions, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'lecture_hall_id' })
  lectureHall: Relation<LectureHall>;

  @Column({ type: 'enum', enum: TransactionType })
  type: TransactionType;

  @Column({ type: 'enum', enum: TransactionStatus, default: TransactionStatus.ACTIVE })
  status: TransactionStatus;

  /** Ghi chú bổ sung (thiết bị bị hỏng, ghi nhận sự cố...) */
  @Column({ type: 'text', nullable: true })
  note: string | null;

  /** Idempotency key do Kiosk sinh khi tạo giao dịch mượn (đặc biệt khi đồng bộ offline) */
  @Index({ unique: true })
  @Column({ name: 'client_tx_id', type: 'varchar', length: 64, nullable: true })
  clientTxId: string | null;

  /** Idempotency key do Kiosk sinh khi đồng bộ giao dịch trả */
  @Index({ unique: true })
  @Column({ name: 'return_client_tx_id', type: 'varchar', length: 64, nullable: true })
  returnClientTxId: string | null;

  @CreateDateColumn({ name: 'created_at', type: 'timestamptz' })
  createdAt: Date;

  /** Set khi transaction chuyển sang COMPLETED hoặc CANCELLED */
  @Column({ name: 'completed_at', type: 'timestamptz', nullable: true })
  completedAt: Date | null;

  @OneToMany(() => TransactionItem, (item) => item.transaction, { cascade: ['insert'] })
  items: Relation<TransactionItem[]>;
}
