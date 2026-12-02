import { IsUUID, IsArray, ArrayNotEmpty, ArrayUnique, IsOptional, IsString, MaxLength, IsISO8601 } from 'class-validator';

export class BorrowDto {
  @IsUUID()
  teacherId: string;

  @IsArray()
  @ArrayNotEmpty()
  @ArrayUnique()
  @IsUUID('4', { each: true })
  equipmentIds: string[];

  @IsOptional()
  @IsUUID()
  lectureHallId?: string;

  @IsOptional()
  @IsString()
  @MaxLength(64)
  clientTxId?: string;

  @IsOptional()
  @IsISO8601()
  occurredAt?: string;
}
