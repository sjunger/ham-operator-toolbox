! C-Schnittstelle zu JTTY (WSJT-X 3.2.0-rc1, lib/jtty, GPL-3.0) für HAM Operator Toolbox.
!
! jtty_c_encode : Text (≤ 80 Zeichen, nullterminiert) → Kanalsymbole (4 Töne, 59 je Rahmen) und die
!                 normalisierte Nachricht, wie sie gesendet wird. Rückgabe: Zahl der Symbole (0 = ungültig).
! jtty_c_wave   : Kanalsymbole → reelles Audio bei 12 kS/s (4-GFSK, BT 2,0, 384 Samples/Symbol), Ton 0 bei f0.
! jtty_c_feed   : fortlaufenden Empfangspuffer (int16, 12 kS/s) übergeben; kz = gültige Länge. Ein kürzerer
!                 Puffer als beim letzten Aufruf startet die Suche neu (wie in WSJT-X).
! jtty_c_updates: neue bzw. fortgeschriebene Nachrichten abholen (höchstens 30 je Aufruf).
! jtty_c_fftw_zeitlimit: Höchstzeit je FFTW-Plan in Sekunden. Der Decoder plant seine Sync-FFTs mit FFTW_MEASURE;
!                 ohne Grenze dauert das mit dem FFTW von Linux arm64 rund 30 s (Pi 4: Minuten), unter macOS kaum.

subroutine jtty_c_encode(cmsg,itone,nsym,cnorm) bind(C,name='jtty_c_encode')
  use iso_c_binding, only: c_char,c_int,c_null_char
  implicit none
  character(kind=c_char), intent(in)  :: cmsg(81)
  integer(c_int), intent(out)         :: itone(59*16)
  integer(c_int), intent(out)         :: nsym
  character(kind=c_char), intent(out) :: cnorm(81)
  character*80 :: umsg
  integer :: i, it(59*16), n
  umsg=' '
  do i=1,80
     if(cmsg(i).eq.c_null_char) exit
     umsg(i:i)=cmsg(i)
  enddo
  call genjtty(umsg,it,n)
  nsym=n
  if(n.gt.0) itone(1:n)=it(1:n)
  do i=1,80
     cnorm(i)=umsg(i:i)
  enddo
  cnorm(81)=c_null_char
end subroutine jtty_c_encode

subroutine jtty_c_wave(itone,nsym,f0,wave,nwave) bind(C,name='jtty_c_wave')
  use iso_c_binding, only: c_int,c_float
  implicit none
  integer(c_int), intent(in) :: itone(*)
  integer(c_int), value      :: nsym
  real(c_float), value       :: f0
  real(c_float), intent(out) :: wave(*)
  integer(c_int), intent(inout) :: nwave
  complex, allocatable :: cwave(:)
  integer :: n
  ! gen_jttywave erzeugt genau nsym*384 Samples; eine größere Länge liest über das Ende seines Puffers hinaus
  n=min(nwave,nsym*384)
  allocate(cwave(n))
  call gen_jttywave(itone,nsym,384,2.0,12000.0,f0,cwave,wave,0,n)
  nwave=n
end subroutine jtty_c_wave

subroutine jtty_c_feed(iwave,kz,nfa,nfb,f0,ftol) bind(C,name='jtty_c_feed')
  use iso_c_binding, only: c_int,c_int16_t,c_float
  implicit none
  integer(c_int16_t), intent(in) :: iwave(*)
  integer(c_int), value :: kz,nfa,nfb
  real(c_float), value  :: f0,ftol
  call rjtty_sub(iwave,kz,384,nfa,nfb,f0,ftol)
end subroutine jtty_c_feed

subroutine jtty_c_updates(text,ids,freqs,tsync,eom,count) bind(C,name='jtty_c_updates')
  use iso_c_binding, only: c_char,c_int,c_int64_t,c_float,c_bool
  use iso_fortran_env, only: int64
  implicit none
  character(kind=c_char), intent(out) :: text(30*80)
  integer(c_int64_t), intent(out) :: ids(30)
  real(c_float), intent(out) :: freqs(30),tsync(30)
  logical(c_bool), intent(out) :: eom(30)
  integer(c_int), intent(out) :: count
  character(len=30*80) :: blocks
  integer(int64) :: mid(30)
  real :: f(30),ts(30)
  logical*1 :: e(30)
  integer :: n,i
  interface
     subroutine jtty_get_updates(text_blocks,message_ids,frequencies,start_tsync,eom,count)
       use iso_fortran_env, only: int64
       character(len=30*80), intent(out) :: text_blocks
       integer(int64), intent(out) :: message_ids(30)
       real, intent(out) :: frequencies(30),start_tsync(30)
       logical*1, intent(out) :: eom(30)
       integer, intent(out) :: count
     end subroutine
  end interface
  call jtty_get_updates(blocks,mid,f,ts,e,n)
  count=n
  do i=1,30*80
     text(i)=blocks(i:i)
  enddo
  ids=mid; freqs=f; tsync=ts
  do i=1,30
     eom(i)=logical(e(i),c_bool)
  enddo
end subroutine jtty_c_updates

subroutine jtty_c_fftw_zeitlimit(sekunden) bind(C,name='jtty_c_fftw_zeitlimit')
  use iso_c_binding, only: c_double
  implicit none
  real(c_double), value :: sekunden
  interface
     subroutine fftwf_set_timelimit(t) bind(C,name='fftwf_set_timelimit')
       import c_double
       real(c_double), value :: t
     end subroutine fftwf_set_timelimit
  end interface
  call fftwf_set_timelimit(sekunden)
end subroutine jtty_c_fftw_zeitlimit
