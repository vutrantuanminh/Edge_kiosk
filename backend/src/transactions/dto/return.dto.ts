import { IsUUID, IsArray, ArrayNotEmpty, ArrayUnique, IsString, IsOptional, MaxLength, IsISO8601 } from 'class-validator';

export class ReturnDto {
  @IsUUID()
  teacherId: string;

  @IsArray()
  @ArrayNotEmpty()
  @ArrayUnique()
  @IsString({ each: true })
  scannedEpcList: string[];

  @IsOptional()
  @IsString()
  @MaxLength(64)
  clientTxId?: string;

  @IsOptional()
  @IsISO8601()
  occurredAt?: string;
}
