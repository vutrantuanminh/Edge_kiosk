import {
  Entity,
  PrimaryGeneratedColumn,
  Column,
  CreateDateColumn,
  ManyToOne,
  JoinColumn,
  Index,
  type Relation,
} from 'typeorm';
import { Transaction } from './transaction.entity.js';
import { Equipment } from '../equipments/equipment.entity.js';

export enum ItemStatus {
  BORROWED = 'borrowed',   // đang mượn, chưa trả
  RETURNED = 'returned',   // đã trả đúng
  DAMAGED = 'damaged',     // báo hỏng khi trả
  LOST = 'lost',           // báo mất khi trả
  MISSING = 'missing',     // mượn nhưng không quét/không báo khi trả
  WRONG = 'wrong',         // quét thiết bị không thuộc transaction này
}

@Entity('transaction_items')
@Index(['transactionId']) // tìm tất cả items của 1 transaction
export class TransactionItem {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @Column({ name: 'transaction_id', type: 'uuid' })
  transactionId: string;

  @ManyToOne(() => Transaction, (tx) => tx.items, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'transaction_id' })
  transaction: Relation<Transaction>;

  @Column({ name: 'equipment_id', type: 'uuid' })
  equipmentId: string;

  @ManyToOne(() => Equipment, (eq) => eq.transactionItems, { onDelete: 'RESTRICT' })
  @JoinColumn({ name: 'equipment_id' })
  equipment: Relation<Equipment>;

  @Column({ name: 'item_status', type: 'enum', enum: ItemStatus })
  itemStatus: ItemStatus;

  /** Thời điểm RFID scan thiết bị này */
  @CreateDateColumn({ name: 'scanned_at', type: 'timestamptz' })
  scannedAt: Date;
}
