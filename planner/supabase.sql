-- 별빛 사무소(거울던전 런 플래너): 공유 빌드 테이블
-- Supabase 대시보드 > SQL Editor 에 통째로 붙여넣고 Run 을 누르세요.
create table if not exists public.builds (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  nick text not null default '' check (char_length(nick) <= 20),
  title text not null check (char_length(title) between 1 and 40),
  note text not null default '' check (char_length(note) <= 400),
  plan jsonb not null check (pg_column_size(plan) < 200000),
  created_at timestamptz not null default now()
);
alter table public.builds enable row level security;

drop policy if exists "누구나 읽기" on public.builds;
create policy "누구나 읽기" on public.builds for select to anon, authenticated using (true);
drop policy if exists "내 것만 올리기" on public.builds;
create policy "내 것만 올리기" on public.builds for insert to authenticated with check (user_id = auth.uid());
drop policy if exists "내 것만 지우기" on public.builds;
create policy "내 것만 지우기" on public.builds for delete to authenticated using (user_id = auth.uid());

-- 1인(브라우저)당 10개 제한
create or replace function public.builds_limit() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from public.builds where user_id = new.user_id) >= 10 then
    raise exception 'build limit 10';
  end if;
  return new;
end $$;
drop trigger if exists builds_limit on public.builds;
create trigger builds_limit before insert on public.builds for each row execute function public.builds_limit();
