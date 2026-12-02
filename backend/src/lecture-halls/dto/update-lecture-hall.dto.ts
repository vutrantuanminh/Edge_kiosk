import { IsString, IsNotEmpty, IsOptional, MaxLength } from 'class-validator';

export class UpdateLectureHallDto {
  @IsOptional()
  @IsString()
  @IsNotEmpty()
  @MaxLength(20)
  code?: string;

  @IsOptional()
  @IsString()
  @IsNotEmpty()
  @MaxLength(100)
  name?: string;

  @IsOptional()
  @IsString()
  @MaxLength(255)
  location?: string;
}

