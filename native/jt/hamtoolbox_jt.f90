! C-Schnittstelle zu JT65 und JT4 aus WSJT-X (lib/, GPL-3.0) für HAM Operator Toolbox.
!
! jt65_c_encode : Nachricht (≤ 22 Zeichen, nullterminiert) → 126 Töne (0 = Sync, 2…65 = Daten) und die
!                 Nachricht, wie sie empfangen wird. Rückgabe itype (Nachrichtentyp; 0 = ungültig).
! jt4_c_encode  : Nachricht → 206 Töne (0…3). Rückgabe wie oben.
! jt65_c_decode : 60 s reelles Audio bei 12 kS/s → Dekodierungen (höchstens 50).
! jt4_c_decode  : 60 s reelles Audio bei 11025 S/s → Dekodierungen.
!
! Ergebnisse je Dekodierung: Text (22 Zeichen), S/N (dB), DT (s), Frequenz (Hz), Drift (Hz/min), Sync.

module hamtoolbox_jt_ergebnis
  implicit none
  integer, parameter :: MAXERG=50
  integer :: n_erg=0
  character(len=22) :: e_text(MAXERG)
  integer :: e_snr(MAXERG), e_freq(MAXERG), e_drift(MAXERG)
  real :: e_dt(MAXERG), e_sync(MAXERG)
contains
  subroutine merken(text,snr,dt,freq,drift,sync)
    character(len=22), intent(in) :: text
    integer, intent(in) :: snr,freq,drift
    real, intent(in) :: dt,sync
    integer :: i
    if(len_trim(text).eq.0) return
    do i=1,n_erg
       if(e_text(i).eq.text .and. abs(e_freq(i)-freq).le.10) return
    enddo
    if(n_erg.ge.MAXERG) return
    n_erg=n_erg+1
    e_text(n_erg)=text
    e_snr(n_erg)=snr
    e_dt(n_erg)=dt
    e_freq(n_erg)=freq
    e_drift(n_erg)=drift
    e_sync(n_erg)=sync
  end subroutine merken

  subroutine ausgeben(ctext,snr,dt,freq,drift,sync,n)
    use iso_c_binding, only: c_char,c_int,c_float
    character(kind=c_char), intent(out) :: ctext(22*MAXERG)
    integer(c_int), intent(out) :: snr(MAXERG),freq(MAXERG),drift(MAXERG),n
    real(c_float), intent(out) :: dt(MAXERG),sync(MAXERG)
    integer :: i,j
    n=n_erg
    do i=1,n_erg
       do j=1,22
          ctext((i-1)*22+j)=e_text(i)(j:j)
       enddo
       snr(i)=e_snr(i)
       dt(i)=e_dt(i)
       freq(i)=e_freq(i)
       drift(i)=e_drift(i)
       sync(i)=e_sync(i)
    enddo
  end subroutine ausgeben
end module hamtoolbox_jt_ergebnis

module hamtoolbox_jt_dec
  use jt65_decode
  use jt4_decode
  use hamtoolbox_jt_ergebnis
  implicit none
  type(jt65_decoder), save :: dec65
  type(jt4_decoder), save :: dec4
contains
  subroutine cb65(this,sync,snr,dt,freq,drift,nflip,width,decoded,ft,qual,nsmo,nsum,minsync)
    class(jt65_decoder), intent(inout) :: this
    real, intent(in) :: sync
    integer, intent(in) :: snr
    real, intent(in) :: dt
    integer, intent(in) :: freq,drift,nflip
    real, intent(in) :: width
    character(len=22), intent(in) :: decoded
    integer, intent(in) :: ft,qual,nsmo,nsum,minsync
    ! Wie WSJT-X (decoder.f90, jt65_decoded): ft = 0 ist nur eine Synchronmeldung – im VHF-Betrieb steht
    ! dann noch der Text eines früheren Kandidaten im Puffer. Tiefensuche (ft = 2) erst ab Güte 3.
    if(ft.lt.1) return
    if(ft.eq.2 .and. qual.lt.3) return
    call merken(decoded,snr,dt,freq,drift,sync)
  end subroutine cb65

  subroutine cb4(this,snr,dt,freq,have_sync,sync,is_deep,decoded,qual,ich,is_average,ave)
    class(jt4_decoder), intent(inout) :: this
    integer, intent(in) :: snr
    real, intent(in) :: dt
    integer, intent(in) :: freq
    logical, intent(in) :: have_sync,is_deep
    character(len=1), intent(in) :: sync
    character(len=22), intent(in) :: decoded
    real, intent(in) :: qual
    integer, intent(in) :: ich
    logical, intent(in) :: is_average
    integer, intent(in) :: ave
    if(.not.have_sync) return
    if(is_deep .and. qual.lt.3.0) return     ! Deep-Search-Treffer mit geringer Güte verwerfen
    call merken(decoded,snr,dt,freq,0,0.0)
  end subroutine cb4
end module hamtoolbox_jt_dec

subroutine jt_c_text(cmsg,msg)
  use iso_c_binding, only: c_char,c_null_char
  character(kind=c_char), intent(in) :: cmsg(23)
  character(len=22), intent(out) :: msg
  integer :: i
  msg=' '
  do i=1,22
     if(cmsg(i).eq.c_null_char) exit
     msg(i:i)=cmsg(i)
  enddo
end subroutine jt_c_text

function jt65_c_encode(cmsg,itone,csent) bind(C,name='jt65_c_encode') result(itype)
  use iso_c_binding, only: c_char,c_int
  implicit none
  character(kind=c_char), intent(in)  :: cmsg(23)
  integer(c_int), intent(out)         :: itone(126)
  character(kind=c_char), intent(out) :: csent(23)
  integer(c_int) :: itype
  character(len=1) :: m(23)
  integer :: i
  interface
     subroutine gen65(msg00,ichk,msgsent0,itone,itype) bind(c)
       character*1 msg00(23),msgsent0(23)
       integer ichk,itone(126),itype
     end subroutine gen65
  end interface
  do i=1,23
     m(i)=cmsg(i)
  enddo
  itype=0
  call gen65(m,0,csent,itone,itype)
end function jt65_c_encode

function jt4_c_encode(cmsg,itone,csent) bind(C,name='jt4_c_encode') result(itype)
  use iso_c_binding, only: c_char,c_int,c_null_char
  implicit none
  character(kind=c_char), intent(in)  :: cmsg(23)
  integer(c_int), intent(out)         :: itone(206)
  character(kind=c_char), intent(out) :: csent(23)
  integer(c_int) :: itype
  character(len=22) :: msg,sent
  integer :: i
  call jt_c_text(cmsg,msg)
  itype=0
  call gen4(msg,0,sent,itone,itype)
  do i=1,22
     csent(i)=sent(i:i)
  enddo
  csent(23)=c_null_char
end function jt4_c_encode

subroutine jt65_c_decode(dd,npts,nf1,nf2,nfqso,ntol,nsubmode,ndepth,cmycall,chiscall,chisgrid, &
     ctext,snr,dt,freq,drift,sync,n) bind(C,name='jt65_c_decode')
  use iso_c_binding, only: c_char,c_int,c_float
  use hamtoolbox_jt_dec
  implicit none
  integer(c_int), value :: npts,nf1,nf2,nfqso,ntol,nsubmode,ndepth
  real(c_float), intent(in) :: dd(npts)
  character(kind=c_char), intent(in) :: cmycall(13),chiscall(13),chisgrid(7)
  character(kind=c_char), intent(out) :: ctext(22*MAXERG)
  integer(c_int), intent(out) :: snr(MAXERG),freq(MAXERG),drift(MAXERG),n
  real(c_float), intent(out) :: dt(MAXERG),sync(MAXERG)
  real, allocatable :: d(:)
  character(len=12) :: mycall,hiscall
  character(len=6) :: hisgrid
  integer :: i
  allocate(d(60*12000))
  d=0.
  d(1:min(npts,60*12000))=dd(1:min(npts,60*12000))
  mycall=' '; hiscall=' '; hisgrid=' '
  do i=1,12
     if(ichar(cmycall(i)).eq.0) exit
     mycall(i:i)=cmycall(i)
  enddo
  do i=1,12
     if(ichar(chiscall(i)).eq.0) exit
     hiscall(i:i)=chiscall(i)
  enddo
  do i=1,6
     if(ichar(chisgrid(i)).eq.0) exit
     hisgrid(i:i)=chisgrid(i)
  enddo
  n_erg=0
  call dec65%decode(cb65,d,52*12000,.true.,0,nf1,nf2,nfqso,ntol,nsubmode,1, &
       .false.,2,.false.,10000,0,ndepth,0.0,.true.,mycall,hiscall,hisgrid,0,0,.false.)
  call ausgeben(ctext,snr,dt,freq,drift,sync,n)
end subroutine jt65_c_decode

subroutine jt4_c_decode(dd,jz,nfqso,ntol,nsubmode,ndepth,cmycall,chiscall,chisgrid, &
     ctext,snr,dt,freq,drift,sync,n) bind(C,name='jt4_c_decode')
  use iso_c_binding, only: c_char,c_int,c_float
  use hamtoolbox_jt_dec
  implicit none
  integer(c_int), value :: jz,nfqso,ntol,nsubmode,ndepth
  real(c_float), intent(in) :: dd(jz)
  character(kind=c_char), intent(in) :: cmycall(13),chiscall(13),chisgrid(7)
  character(kind=c_char), intent(out) :: ctext(22*MAXERG)
  integer(c_int), intent(out) :: snr(MAXERG),freq(MAXERG),drift(MAXERG),n
  real(c_float), intent(out) :: dt(MAXERG),sync(MAXERG)
  character(len=12) :: mycall,hiscall
  character(len=6) :: hisgrid
  integer :: i,listutc(10)
  real, allocatable :: d(:)
  mycall=' '; hiscall=' '; hisgrid=' '
  do i=1,12
     if(ichar(cmycall(i)).eq.0) exit
     mycall(i:i)=cmycall(i)
  enddo
  do i=1,12
     if(ichar(chiscall(i)).eq.0) exit
     hiscall(i:i)=chiscall(i)
  enddo
  do i=1,6
     if(ichar(chisgrid(i)).eq.0) exit
     hisgrid(i:i)=chisgrid(i)
  enddo
  listutc=0
  allocate(d(jz))
  d=dd(1:jz)
  n_erg=0
  call dec4%decode(cb4,d,jz,0,nfqso,ntol,0.0,1.0,.false.,ndepth,.true.,0,0,nsubmode, &
       mycall,hiscall,hisgrid,0,listutc)
  call ausgeben(ctext,snr,dt,freq,drift,sync,n)
end subroutine jt4_c_decode
