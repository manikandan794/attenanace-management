from pydantic import BaseModel, Field


class AdminLoginRequest(BaseModel):
    hostel_code: str = Field(..., description="e.g. BOYS or GIRLS")
    username: str
    password: str


class AdminChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8)


class StudentLoginRequest(BaseModel):
    hostel_code: str
    register_number: str
    password: str


class StudentChangePasswordRequest(BaseModel):
    # current_password is optional: a forced first-login change already
    # proved identity via the temporary password issued at admission, so
    # we don't demand it twice in that specific flow - see routes/auth.py.
    current_password: str | None = None
    new_password: str = Field(..., min_length=8)


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in_minutes: int
    hostel_code: str
    hostel_name: str
    must_change_password: bool = False


class AdminMeResponse(BaseModel):
    id: int
    username: str
    full_name: str | None
    hostel_code: str
    hostel_name: str

    model_config = {"from_attributes": True}


class StudentMeResponse(BaseModel):
    id: int
    register_number: str
    name: str
    hostel_code: str
    hostel_name: str
    face_registered: bool
    must_change_password: bool
    photo_path: str | None = None

    model_config = {"from_attributes": True}
