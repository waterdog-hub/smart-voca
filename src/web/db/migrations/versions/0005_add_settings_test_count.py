#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 2026-12-02 - smart-voca - 마이그레이션: 설정에 시험 문제 수 기본값(test_count) 추가 (VOCA-FR-061)
# 파일 위치: src/web/db/migrations/versions/
#
# alembic 자동 생성은 CHECK 제약을 감지하지 못하므로 직접 작성했다 (CLAUDE.md 특화 메모).
# 기존 회원 행은 server_default 로 10이 채워진다.

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLite는 제약을 붙이려면 표를 다시 만들어야 해서 batch 모드를 쓴다
    with op.batch_alter_table('settings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('test_count', sa.Integer(), server_default=sa.text('10'), nullable=False))
        batch_op.create_check_constraint(
            batch_op.f('ck_settings_test_count_range'), 'test_count >= 1 AND test_count <= 200'
        )


def downgrade() -> None:
    with op.batch_alter_table('settings', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('ck_settings_test_count_range'), type_='check')
        batch_op.drop_column('test_count')
