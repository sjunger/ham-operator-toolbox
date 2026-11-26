! C-Schnittstelle zu FST4 und FST4W aus WSJT-X (lib/, GPL-3.0) für HAM Operator Toolbox.
!
! fst4_c_encode : Nachricht (≤ 37 Zeichen, nullterminiert), iwspr (0 FST4, 1 FST4W) → 160 Töne (0…3) und die
!                 Nachricht, wie sie empfangen wird.
! fst4_c_decode : Audio (int16, 12 kS/s, ab Periodenbeginn) einer Periode → Dekodierungen (höchstens 50):
!                 Text (37 Zeichen), S/N (dB), DT (s), Frequenz (Hz).

module hamtoolbox_fst4_dec
  use fst4_decode
  implicit none
  integer, parameter :: MAXERG=50
  integer :: n_erg=0
  character(len=37) :: e_text(MAXERG)
  integer :: e_snr(MAXERG)
  real :: e_dt(MAXERG), e_freq(MAXERG)
  type(fst4_decoder), save :: dec
  integer*2, allocatable, save :: puffer(:)
contains
  subroutine cb(this,nutc,sync,nsnr,dt,freq,decoded,nap,qual,ntrperiod,fmid,w50)
    class(fst4_decoder), intent(inout) :: this
    integer, intent(in) :: nutc
    real, intent(in) :: sync
    integer, intent(in) :: nsnr
    real, intent(in) :: dt
    real, intent(in) :: freq
    character(len=37), intent(in) :: decoded
    integer, intent(in) :: nap
    real, intent(in) :: qual
    integer, intent(in) :: ntrperiod
    real, intent(in) :: fmid
    real, intent(in) :: w50
    integer :: i
    if(len_trim(decoded).eq.0) return
    do i=1,n_erg
       if(e_text(i).eq.decoded .and. abs(e_freq(i)-freq).le.5.0) return
    enddo
    if(n_erg.ge.MAXERG) return
    n_erg=n_erg+1
    e_text(n_erg)=decoded
    e_snr(n_erg)=nsnr
    e_dt(n_erg)=dt
    e_freq(n_erg)=freq
  end subroutine cb
end module hamtoolbox_fst4_dec

subroutine fst4_c_encode(cmsg,iwspr,tones,csent) bind(C,name='fst4_c_encode')
  use iso_c_binding, only: c_char,c_int
  implicit none
  character(kind=c_char), intent(in) :: cmsg(37)
  integer(c_int), value :: iwspr
  integer(c_int), intent(out) :: tones(160)
  character(kind=c_char), intent(out) :: csent(37)
  character*37 msg,msgsent
  integer*1 msgbits(101)
  integer i4tone(160),i,iw
  msg=' '
  do i=1,37
     if(cmsg(i).eq.char(0)) exit
     msg(i:i)=cmsg(i)
  enddo
  iw=iwspr
  call genfst4(msg,0,msgsent,msgbits,i4tone,iw)
  tones=i4tone
  do i=1,37
     csent(i)=msgsent(i:i)
  enddo
end subroutine fst4_c_encode

subroutine fst4_c_decode(iwave,n,ntrperiod,nfa,nfb,nfqso,ntol,iwspr,ndepth,cmycall,chiscall,cdatadir, &
     ctext,snr,dt,freq,nout) bind(C,name='fst4_c_decode')
  use iso_c_binding, only: c_char,c_int,c_float,c_int16_t
  use hamtoolbox_fst4_dec
  use prog_args, only: data_dir
  implicit none
  integer(c_int), value :: n,ntrperiod,nfa,nfb,nfqso,ntol,iwspr,ndepth
  integer(c_int16_t), intent(in) :: iwave(n)
  character(kind=c_char), intent(in) :: cmycall(12),chiscall(12),cdatadir(500)
  character(kind=c_char), intent(out) :: ctext(37*MAXERG)
  integer(c_int), intent(out) :: snr(MAXERG),nout
  real(c_float), intent(out) :: dt(MAXERG),freq(MAXERG)
  character*12 mycall,hiscall
  integer i,j,m
  if(.not.allocated(puffer)) allocate(puffer(30*60*12000))
  mycall=' '
  hiscall=' '
  do i=1,12
     if(cmycall(i).eq.char(0)) exit
     mycall(i:i)=cmycall(i)
  enddo
  do i=1,12
     if(chiscall(i).eq.char(0)) exit
     hiscall(i:i)=chiscall(i)
  enddo
  data_dir=' '
  do i=1,500
     if(cdatadir(i).eq.char(0)) exit
     data_dir(i:i)=cdatadir(i)
  enddo
  m=min(n,30*60*12000)
  puffer=0
  puffer(1:m)=iwave(1:m)
  n_erg=0
  call dec%decode(cb,puffer,0,0,nfa,nfb,nfqso,ndepth,ntrperiod,0,ntol,0.0,.false.,.false.,mycall,hiscall,  &
       iwspr,.false.)
  nout=n_erg
  do i=1,n_erg
     do j=1,37
        ctext((i-1)*37+j)=e_text(i)(j:j)
     enddo
     snr(i)=e_snr(i)
     dt(i)=e_dt(i)
     freq(i)=e_freq(i)
  enddo
end subroutine fst4_c_decode
