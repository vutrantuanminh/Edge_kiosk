import {
  Entity,
  PrimaryGeneratedColumn,
  Column,
  CreateDateColumn,
  OneToMany,
  Index,
  type Relation,
} from 'typeorm';
import { Manager } from '../managers/manager.entity.js';
import { Equipment } from '../equipments/equipment.entity.js';
import { Transaction } from '../transactions/transaction.entity.js';

/**
 * Thực thể Giảng đường (LectureHall).
 * Cơ sở lưu trữ vật lý của thiết bị. 1 thiết bị chỉ lưu trữ cố định tại 1 giảng đường.
 */
@Entity('lecture_halls')
export class LectureHall {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @Index({ unique: true })
  @Column({ type: 'varchar', length: 20 })
  code: string; // 'GDA', 'GDB', 'GDC'

  @Column({ type: 'varchar', length: 100 })
  name: string; // 'Giảng đường A'

  @Column({ type: 'varchar', length: 255, nullable: true })
  location: string | null;

  @CreateDateColumn({ name: 'created_at', type: 'timestamptz' })
  createdAt: Date;

  @OneToMany(() => Manager, (manager) => manager.lectureHall)
  managers: Relation<Manager[]>;

  @OneToMany(() => Equipment, (equipment) => equipment.lectureHall)
  equipments: Relation<Equipment[]>;

  @OneToMany(() => Transaction, (tx) => tx.lectureHall)
  transactions: Relation<Transaction[]>;
}

