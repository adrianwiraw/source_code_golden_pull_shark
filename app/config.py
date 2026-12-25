from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="BOT_", extra="ignore"
    )

    gh_token: str
    owner: str
    repo: str
    api_token: str = ""
    base_branch: str = "main"
    merge_method: str = "squash"
    label: str = "automation-bot"

    target_prs: int = 1024
    target_date: str = ""
    daily_cap: int = 52
    hard_max: int = 60
    max_pr_per_hour: int = 20
    min_gap_s: int = 480
    content_budget_per_hour: int = 120
    max_fail_streak: int = 5

    window_start_hour: int = 9
    window_end_hour: int = 23
    tz: str = "Asia/Jakarta"

    dry_run: bool = True
    db_path: str = "bot.db"
    api_base: str = "https://api.github.com"

    @model_validator(mode="after")
    def _sane(self):
        if self.daily_cap > self.hard_max:
            self.daily_cap = self.hard_max
        if not 1 <= self.window_start_hour < self.window_end_hour <= 24:
            raise ValueError("jendela jam tidak valid")
        if self.content_budget_per_hour > 400:
            raise ValueError("budget > 400/jam terlalu dekat plafon 500")
        if self.api_token and len(self.api_token) < 32:
            raise ValueError("BOT_API_TOKEN harus minimal 32 karakter")
        return self


settings = Settings()
