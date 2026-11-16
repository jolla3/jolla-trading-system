//+------------------------------------------------------------------+
//| QualityEngine.mqh                                                 |
//| Opportunity quality = Direction × Location × Context              |
//| NOT indicator-agreement saturation.                               |
//| P0: direction/location split, regime policy, relationships,       |
//|     opportunity freshness (caller enforces state).                |
//+------------------------------------------------------------------+
#ifndef V20_QUALITY_ENGINE_MQH
#define V20_QUALITY_ENGINE_MQH

#include "../Config/V20Config.mqh"
#include "../Core/V20Enums.mqh"
#include "../Core/V20Types.mqh"
#include "../Market/MarketData.mqh"
#include "../Market/CandleEngine.mqh"
#include "../Market/StructureEngine.mqh"
#include "../Market/LiquidityLevels.mqh"
#include "../Market/SessionLiquidity.mqh"
#include "../Market/VolRegime.mqh"
#include "../Market/CandleQuality.mqh"
#include "FVGEngine.mqh"
#include "OrderBlockEngine.mqh"
#include "MomentumEngine.mqh"
#include "SMCConfluence.mqh"
#include "NormalSignalEngine.mqh"

//--- Opportunity lifecycle (event-based re-entry, not cooldown)
enum ENUM_OPPORTUNITY_STATE
  {
   OPP_NEW        = 0,
   OPP_ACTIVE     = 1,
   OPP_CONSUMED   = 2,
   OPP_RETEST     = 3,
   OPP_EXPIRED    = 4,
   OPP_INVALIDATED= 5
  };

struct CandidateScore
  {
   bool            valid;
   ENUM_ENTRY_TYPE strategy;
   int             direction;
   long            event_id;

   // Component evidence (diagnostic)
   int structure;
   int liquidity;
   int displacement;
   int smc;
   int ema;
   int macd;
   int rsi;
   int momentum;
   int htf;
   int volatility;
   int regime_adj;

   // Thesis dimensions
   int direction_quality;   // 0-100 directional agreement
   int candle_quality;      // 0-100 FIRST-CLASS closed-candle evidence
   int location_quality;    // 0-100 location SUPPORT (context, not thesis erase)
   int relationship_bonus;  // event sequencing credit
   int extension_penalty;   // chase risk only (NOT candle quality inverse)
   int conflict_penalty;    // HTF conflict
   bool location_known_bad; // only positive danger evidence, never "unknown"

   int final_score;
   string detail;
  };

struct MarketEvidence
  {
   double atr;
   double body_atr;
   bool   ema_above;
   bool   macd_bull;
   double rsi;
   double momentum;
   double ai;
   bool   h4_bull;
   bool   h4_bear;
   bool   h4_known;
   string normal_detail;
   double close1;
   double ema_dist_atr;     // |close-EMA| / ATR if parseable; else 0
  };

// Opportunity bookkeeping (per symbol chart instance)
int      g_opp_last_direction   = 0;
ENUM_ENTRY_TYPE g_opp_last_strategy = ENTRY_BOS;
long     g_opp_last_event_id    = 0;
datetime g_opp_last_time        = 0;
int      g_opp_last_score       = 0;
long     g_normal_opp_id         = 0;  // deterministic NORMAL opportunity identity
int      g_normal_opp_dir        = 0;
double   g_normal_opp_ref_price  = 0;  // close at opportunity birth
datetime g_normal_opp_born       = 0;
long     g_rel_last_sweep_id     = 0;
datetime g_rel_last_sweep_time   = 0;
int      g_rel_last_sweep_dir    = 0;
long     g_rel_last_bos_id       = 0;
datetime g_rel_last_bos_time     = 0;
int      g_rel_last_bos_dir      = 0;

MarketEvidence QualityEngine_SnapshotEvidence(const double atr)
  {
   MarketEvidence e;
   ZeroMemory(e);
   e.atr = atr;
   e.close1 = Candle_Close(1);
   double body = MathAbs(e.close1 - Candle_Open(1));
   e.body_atr = (atr > 0) ? body / atr : 0.0;

   double ai = 0;
   string det = "";
   NormalSignalEngine_Detect(atr, ai, det);
   e.ai = ai;
   e.normal_detail = det;
   e.ema_above = (StringFind(det, "EMA=ABOVE") >= 0);
   e.macd_bull = (StringFind(det, "MACD=BULL") >= 0);
   e.h4_bull   = (StringFind(det, "H4=BULL") >= 0);
   e.h4_bear   = (StringFind(det, "H4=BEAR") >= 0);
   e.h4_known  = (e.h4_bull || e.h4_bear);
   return e;
  }

int QualityEngine_DispPoints(const double body_atr)
  {
   if(body_atr >= 0.50) return 20;
   if(body_atr >= 0.25) return 12;
   if(body_atr >= 0.10) return 5;
   return 0;
  }

//--- LOCATION multi-source Stage2:
// structure + persistent liquidity + session + FVG + OB + extension
// Classes: KNOWN_GOOD / ACCEPTABLE / UNKNOWN / KNOWN_BAD
// UNKNOWN != BAD, UNKNOWN != GOOD
int QualityEngine_LocationScore(const int direction, const double atr, const MarketEvidence &ev,
                                int &extension_penalty, bool &location_known_bad)
  {
   extension_penalty = 0;
   location_known_bad = false;

   if(atr <= 0)
     {
      extension_penalty = 10;
      return 55; // unknown geometry → neutral
     }

   int parts = 0;
   int sum   = 0;
   int known_sources = 0;

   // A) Structure proximity (optional)
   SwingPoint sp;
   bool have_struct = false;
   if(direction == SIGNAL_BUY)
      have_struct = StructureEngine_GetLatestValidHL(sp);
   else
      have_struct = StructureEngine_GetLatestValidLH(sp);

   if(have_struct && sp.price > 0)
     {
      known_sources++;
      double dist_atr = MathAbs(ev.close1 - sp.price) / atr;
      int struct_loc;
      // Far from old HL/LH is common after displacement — extended, not KNOWN_BAD
      if(dist_atr <= 0.50)      struct_loc = 90;
      else if(dist_atr <= 1.00)  struct_loc = 75;
      else if(dist_atr <= 2.00)  { struct_loc = 55; extension_penalty += 4; }
      else if(dist_atr <= 3.50)  { struct_loc = 42; extension_penalty += 8; }
      else                      { struct_loc = 35; extension_penalty += 12; }
      sum += struct_loc; parts++;
     }

   // B) Persistent liquidity (76586 levels)
   double liq_px = 0, liq_dist = 0;
   bool want_high = (direction == SIGNAL_SELL); // sell near highs liquidity
   if(LiquidityLevels_NearestActive(want_high, liq_px, liq_dist))
     {
      known_sources++;
      double d_atr = liq_dist / atr;
      int liq_loc;
      if(d_atr <= 0.40)      liq_loc = 88;
      else if(d_atr <= 0.90)  liq_loc = 70;
      else if(d_atr <= 1.50)  liq_loc = 55;
      else                   liq_loc = 40;
      sum += liq_loc; parts++;
     }

   // C) Session liquidity proximity (76756 context)
   double sess_lvl = 0, sess_dist = 0; string sess_tag = "";
   if(SessionLiquidity_NearestLevel(sess_lvl, sess_dist, sess_tag))
     {
      known_sources++;
      double d_atr = sess_dist / atr;
      int s_loc;
      if(d_atr <= 0.35)      s_loc = 85;
      else if(d_atr <= 0.80)  s_loc = 68;
      else if(d_atr <= 1.50)  s_loc = 52;
      else                   s_loc = 42;
      sum += s_loc; parts++;
     }
   // Opposing session liquidity tight = worse location
   double opp_sess = 0;
   if(SessionLiquidity_OpposingNear(direction, atr, opp_sess))
     {
      extension_penalty += 5;
     }

   // D) FVG proximity (74209)
   FVGZone fvg;
   if(FVGEngine_HasActive(direction, fvg))
     {
      known_sources++;
      double mid_z = 0.5 * (fvg.upper + fvg.lower);
      double d_atr = MathAbs(ev.close1 - mid_z) / atr;
      int f_loc = (d_atr <= 0.50) ? 86 : (d_atr <= 1.20 ? 65 : 48);
      sum += f_loc; parts++;
     }

   // E) Order block proximity (76878)
   OrderBlockZone ob;
   if(OrderBlockEngine_HasActive(direction, ob))
     {
      known_sources++;
      double mid_z = 0.5 * (ob.upper + ob.lower);
      double d_atr = MathAbs(ev.close1 - mid_z) / atr;
      int o_loc = (d_atr <= 0.50) ? 88 : (d_atr <= 1.20 ? 68 : 50);
      sum += o_loc; parts++;
     }

   // F) Extension risk dimension ONLY (large body != bad location)
   // Large displacement is positive for CQ/DIR; chase risk is a separate penalty.
   int ext_loc = 70;
   if(ev.body_atr >= 1.50)
     { ext_loc = 45; extension_penalty += 10; }  // extreme expansion: chase risk
   else if(ev.body_atr >= 1.00)
     { ext_loc = 55; extension_penalty += 6; }
   else if(ev.body_atr >= 0.60)
     { ext_loc = 62; extension_penalty += 3; }
   else if(ev.body_atr >= 0.25)
     { ext_loc = 72; }
   else
     { ext_loc = 68; }
   sum += ext_loc; parts++;

   // G) Opposing structure room
   SwingPoint opp;
   bool have_opp = false;
   if(direction == SIGNAL_BUY)
      have_opp = StructureEngine_GetLatestValidLH(opp);
   else
      have_opp = StructureEngine_GetLatestValidHL(opp);
   if(have_opp && opp.price > 0)
     {
      known_sources++;
      double room = MathAbs(opp.price - ev.close1) / atr;
      int room_loc;
      if(room >= 1.5)     room_loc = 80;
      else if(room >= 0.8) room_loc = 65;
      else if(room >= 0.4) room_loc = 45;
      else                 { room_loc = 28; extension_penalty += 6; }
      sum += room_loc; parts++;
     }

   if(parts <= 0)
      return 55;

   int loc = sum / parts;
   if(loc < 0) loc = 0;
   if(loc > 100) loc = 100;

   // UNKNOWN path: absence of anchors is neutral, not bad
   if(known_sources == 0 && loc < 50)
      loc = 55;

   // KNOWN_BAD only with POSITIVE danger: extreme expansion into tight opposition
   if(ev.body_atr >= 1.80 && extension_penalty >= 16)
      location_known_bad = true;
   // Extreme into opposing structure very close
   if(have_opp && opp.price > 0)
     {
      double room = MathAbs(opp.price - ev.close1) / atr;
      if(ev.body_atr >= 1.20 && room < 0.35)
         location_known_bad = true;
     }

   return loc;
  }

ENUM_LOCATION_CLASS QualityEngine_ClassifyLocation(const int loc, const bool known_bad, const int known_hint)
  {
   if(known_bad || loc < 35) return LOC_KNOWN_BAD;
   if(loc >= 75) return LOC_KNOWN_GOOD;
   if(loc >= 55) return LOC_ACCEPTABLE;
   // low score but not known-bad → still can be unknown/weak
   if(known_hint <= 0) return LOC_UNKNOWN;
   return LOC_ACCEPTABLE;
  }

//--- DIRECTION quality only (indicators + HTF + soft structure label)
int QualityEngine_DirectionScore(const int direction, const MarketEvidence &ev,
                                 const int structure_pts, const int disp_pts,
                                 const int mom_pts, const int ema_pts, const int macd_pts, const int htf_pts)
  {
   // Weighted directional agreement — capped so it cannot alone make final=100
   int dir = 20; // base
   dir += MathMin(structure_pts, 18);
   dir += MathMin(disp_pts, 20);
   dir += MathMin(mom_pts, 18);
   dir += MathMin(ema_pts, 8);
   dir += MathMin(macd_pts, 8);
   dir += MathMin(htf_pts > 0 ? htf_pts : 0, 12);
   if(htf_pts < 0) dir += htf_pts; // conflict already negative

   if(dir < 0) dir = 0;
   if(dir > 100) dir = 100;
   return dir;
  }

//--- REGIME as POLICY (multiplicative preference, not tiny additive)
// Returns multiplier in percent points adjustment applied after dir/loc blend.
int QualityEngine_RegimePolicy(const int direction, const ENUM_ENTRY_TYPE strat,
                               const int location_q, const int direction_q)
  {
   ENUM_MARKET_STATE st = g_struct.state;
   bool aligned = (direction == SIGNAL_BUY && st == MARKET_BULLISH) ||
                  (direction == SIGNAL_SELL && st == MARKET_BEARISH);
   bool adverse = (direction == SIGNAL_BUY && st == MARKET_BEARISH) ||
                  (direction == SIGNAL_SELL && st == MARKET_BULLISH);
   bool neutral = (st == MARKET_NEUTRAL || st == MARKET_TRANSITION);

   // Continuation in aligned regime
   if(aligned)
     {
      if(strat == ENTRY_BOS || strat == ENTRY_NORMAL) return 8;
      if(strat == ENTRY_SWEEP) return 4; // pullback sweep still ok
     }

   // Against regime: tax, do not annihilate liquidity-reversal setups
   if(adverse)
     {
      if(strat == ENTRY_SWEEP && location_q >= 55)
         return -6;  // sweeps are often counter-regime by definition
      if(location_q >= 70 && direction_q >= 70)
         return -5;
      if(location_q >= 55)
         return -10;
      return -15;
     }

   // Neutral/chop: sweeps with location are preferred mean-reversion tools
   if(neutral)
     {
      if(strat == ENTRY_SWEEP && location_q >= 50) return 5;
      if(strat == ENTRY_BOS) return (location_q >= 60) ? -2 : -8;
      if(strat == ENTRY_NORMAL) return (location_q >= 55) ? 0 : -6;
     }
   return 0;
  }

//--- Temporal relationship credit using recent event memory
int QualityEngine_RelationshipBonus(const ENUM_ENTRY_TYPE strat, const int direction,
                                    const int disp_pts, const int liq_pts, const int smc_pts,
                                    const long event_id)
  {
   int bonus = 0;
   datetime now = TimeCurrent();

   if(strat == ENTRY_SWEEP)
     {
      // Record sweep for later BOS linkage
      g_rel_last_sweep_id = event_id;
      g_rel_last_sweep_time = now;
      g_rel_last_sweep_dir = direction;
      if(disp_pts >= 12) bonus += 10;          // sweep → displacement
      else if(disp_pts < 5) bonus -= 10;       // sweep without follow-through
     }

   if(strat == ENTRY_BOS)
     {
      g_rel_last_bos_id = event_id;
      g_rel_last_bos_time = now;
      g_rel_last_bos_dir = direction;
      // SWEEP → DISPLACEMENT → BOS (same direction, recent)
      if(g_rel_last_sweep_id != 0 && g_rel_last_sweep_dir == direction &&
         (now - g_rel_last_sweep_time) <= 6 * PeriodSeconds())
         bonus += 12;
      // SWEEP opposite then BOS = possible failure reversal sequence
      if(g_rel_last_sweep_id != 0 && g_rel_last_sweep_dir != direction &&
         (now - g_rel_last_sweep_time) <= 6 * PeriodSeconds())
         bonus += 8;
      if(liq_pts >= 10 || smc_pts >= 8) bonus += 6;
      if(disp_pts < 5 && smc_pts < 4) bonus -= 10; // shallow naked BOS
     }

   if(strat == ENTRY_NORMAL)
     {
      // BOS → retest/continuation: recent same-dir BOS supports NORMAL
      if(g_rel_last_bos_id != 0 && g_rel_last_bos_dir == direction &&
         (now - g_rel_last_bos_time) <= 8 * PeriodSeconds())
         bonus += 8;
      // Do NOT require large displacement body for NORMAL continuation
      if(disp_pts == 0) bonus -= 2; // mild only
     }

   return bonus;
  }

//--- Final opportunity quality from dir + loc + policy + penalties
int QualityEngine_Finalize(CandidateScore &c)
  {
   // THESIS STRENGTH (location is SUPPORT, not 40% erase)
   // DIR 25% + CANDLE 25% + EVENT 20% + LOCATION 15% + MOMENTUM-ish 5% components residual
   // then +/- relationship, regime, extension_penalty, conflict
   if(c.candle_quality < 0) c.candle_quality = 0;
   if(c.candle_quality > 100) c.candle_quality = 100;

   int event_q = MathMax(0, MathMin(100, c.structure * 2 + c.liquidity * 2 + c.smc + c.displacement));
   // structure/liq are small ints — normalize roughly
   event_q = MathMax(0, MathMin(100,
        (c.structure > 0 ? 20 : 0) + (c.liquidity > 0 ? 25 : 0) +
        MathMin(25, c.smc) + MathMin(30, c.displacement)));

   double blend =
        0.25 * (double)c.direction_quality
      + 0.25 * (double)c.candle_quality
      + 0.20 * (double)event_q
      + 0.15 * (double)c.location_quality
      + 0.15 * (double)MathMin(100, c.momentum * 4 + c.displacement);

   int score = (int)MathRound(blend);
   score += c.relationship_bonus;
   score += c.regime_adj;
   score -= c.extension_penalty;   // chase risk only
   score += VolRegime_ScoreAdj(c.displacement >= 12 ? 1 : 0);
   score -= c.conflict_penalty;

   // Soft ceiling only if BOTH candle and dir are mediocre
   if(c.candle_quality < 70 && c.direction_quality < 70)
     {
      if(score > 88) score = 88;
     }
   // Cap only true KNOWN_BAD
   if(c.location_known_bad && score > 65)
      score = 65;

   if(score > 100) score = 100;
   if(score < 0) score = 0;
   c.final_score = score;

   // Interpretable breakdown
   string loc_class = c.location_known_bad ? "KNOWN_BAD" :
                      (c.location_quality >= 75 ? "KNOWN_GOOD" :
                       (c.location_quality >= 55 ? "ACCEPTABLE" :
                        (c.location_quality >= 40 ? "UNKNOWN" : "WEAK")));
   c.detail = StringFormat(
      "DIR=%d CANDLE=%d EVENT=%d LOC=%d MOM=%d DISP=%d | EXT=%d REG=%d REL=%d | FINAL=%d class=%s",
      c.direction_quality, c.candle_quality, event_q, c.location_quality,
      c.momentum, c.displacement, c.extension_penalty, c.regime_adj, c.relationship_bonus,
      score, loc_class);
   return score;
  }

void QualityEngine_FillDirectionComponents(CandidateScore &c, const int direction,
                                           const MarketEvidence &ev,
                                           const int ema_max, const int macd_max, const int htf_pos, const int htf_neg)
  {
   if(direction == SIGNAL_BUY)
     {
      if(ev.ema_above) c.ema = ema_max;
      if(ev.macd_bull) c.macd = macd_max;
      if(ev.h4_bull) c.htf = htf_pos;
      else if(ev.h4_bear) c.htf = htf_neg;
     }
   else
     {
      if(StringFind(ev.normal_detail, "EMA=BELOW") >= 0) c.ema = ema_max;
      else if(!ev.ema_above && StringFind(ev.normal_detail, "EMA=") >= 0) c.ema = ema_max;
      if(StringFind(ev.normal_detail, "MACD=BEAR") >= 0) c.macd = macd_max;
      else if(!ev.macd_bull && StringFind(ev.normal_detail, "MACD=") >= 0) c.macd = macd_max / 2;
      if(ev.h4_bear) c.htf = htf_pos;
      else if(ev.h4_bull) c.htf = htf_neg;
     }
   if(c.htf < 0) c.conflict_penalty += 6;
  }

CandidateScore QualityEngine_ScoreBOS(const BOSEventData &bos, const double atr, const MarketEvidence &ev)
  {
   CandidateScore c;
   ZeroMemory(c);
   c.valid = true;
   c.strategy = ENTRY_BOS;
   c.direction = bos.direction;
   c.event_id = bos.id;

   double body_atr = (atr > 0) ? bos.body_size / atr : 0;
   c.displacement = QualityEngine_DispPoints(body_atr);
   c.structure = (c.displacement >= 12) ? 18 : (c.displacement >= 5 ? 10 : 4);
   c.liquidity = 0;
   SMCConfluence smc = SMC_Evaluate(bos.direction);
   c.smc = smc.score_bonus;
   c.volatility = (atr > 0) ? 4 : 0;

   QualityEngine_FillDirectionComponents(c, bos.direction, ev, 6, 6, 10, -8);

   c.direction_quality = QualityEngine_DirectionScore(bos.direction, ev, c.structure, c.displacement,
                                                      0, c.ema, c.macd, c.htf);
   CandleQuality cq = CandleQuality_Evaluate(atr, bos.direction);
   c.candle_quality = cq.score;
   // Impulse BOS: strong body is POSITIVE for candle/displacement, not a location crime
   if(cq.body_atr >= 0.50) c.displacement = MathMax(c.displacement, QualityEngine_DispPoints(cq.body_atr));

   c.location_quality = QualityEngine_LocationScore(bos.direction, atr, ev, c.extension_penalty, c.location_known_bad);
   c.relationship_bonus = QualityEngine_RelationshipBonus(ENTRY_BOS, bos.direction, c.displacement, c.liquidity, c.smc, c.event_id);
   c.regime_adj = QualityEngine_RegimePolicy(bos.direction, ENTRY_BOS, c.location_quality, c.direction_quality);

   QualityEngine_Finalize(c); // sets c.detail breakdown
   return c;
  }

CandidateScore QualityEngine_ScoreSweep(const SweepEventData &sw, const double atr, const MarketEvidence &ev)
  {
   CandidateScore c;
   ZeroMemory(c);
   c.valid = true;
   c.strategy = ENTRY_SWEEP;
   c.direction = sw.direction;
   c.event_id = sw.id;

   // Sweep thesis strength (not EMA agreement)
   c.liquidity = 22;   // confirmed level + close back inside already required upstream
   c.structure = 14;
   c.displacement = QualityEngine_DispPoints(ev.body_atr);
   SMCConfluence smc = SMC_Evaluate(sw.direction);
   c.smc = smc.score_bonus;
   c.volatility = (atr > 0) ? 4 : 0;

   QualityEngine_FillDirectionComponents(c, sw.direction, ev, 6, 6, 10, -5);

   int dir = 50;
   dir += MathMin(c.structure, 14);
   dir += MathMin(c.displacement, 20);
   dir += MathMin(c.liquidity, 10);
   dir += MathMin(c.ema, 6);
   dir += MathMin(c.macd, 6);
   dir += MathMin(c.htf > 0 ? c.htf : 0, 8);
   if(c.htf < 0) dir += c.htf / 2;
   if(dir < 0) dir = 0;
   if(dir > 100) dir = 100;
   c.direction_quality = dir;

   CandleQuality cq = CandleQuality_Evaluate(atr, sw.direction);
   c.candle_quality = cq.score;
   if(cq.rejection_buy && sw.direction == SIGNAL_BUY) c.candle_quality = MathMin(100, c.candle_quality + 5);
   if(cq.rejection_sell && sw.direction == SIGNAL_SELL) c.candle_quality = MathMin(100, c.candle_quality + 5);

   c.location_quality = QualityEngine_LocationScore(sw.direction, atr, ev, c.extension_penalty, c.location_known_bad);
   c.relationship_bonus = QualityEngine_RelationshipBonus(ENTRY_SWEEP, sw.direction, c.displacement, c.liquidity, c.smc, c.event_id);
   c.regime_adj = QualityEngine_RegimePolicy(sw.direction, ENTRY_SWEEP, c.location_quality, c.direction_quality);

   QualityEngine_Finalize(c);
   return c;
  }

CandidateScore QualityEngine_ScoreNormal(const int direction, const double atr, const MarketEvidence &ev)
  {
   CandidateScore c;
   ZeroMemory(c);
   if(direction != SIGNAL_BUY && direction != SIGNAL_SELL)
     {
      c.valid = false;
      return c;
     }
   c.valid = true;
   c.strategy = ENTRY_NORMAL;
   c.direction = direction;
   c.event_id = QualityEngine_BuildNormalOppId(direction, ev);

   c.structure = 6;
   c.liquidity = 0;
   c.displacement = QualityEngine_DispPoints(ev.body_atr);
   if(ev.ai >= 85) c.momentum = 18;
   else if(ev.ai >= 70) c.momentum = 12;
   else if(ev.ai >= 50) c.momentum = 6;

   QualityEngine_FillDirectionComponents(c, direction, ev, 8, 8, 12, -10);
   SMCConfluence smc = SMC_Evaluate(direction);
   c.smc = MathMin(smc.score_bonus, 15);
   c.volatility = (atr > 0) ? 4 : 0;

   c.direction_quality = QualityEngine_DirectionScore(direction, ev, c.structure, c.displacement,
                                                      c.momentum, c.ema, c.macd, c.htf);
   CandleQuality cq = CandleQuality_Evaluate(atr, direction);
   c.candle_quality = cq.score;
   MomentumState ms = MomentumEngine_Evaluate(atr);
   if(ms.valid && ms.direction == direction && ms.strength >= 55)
      c.direction_quality = MathMin(100, c.direction_quality + 6);
   c.location_quality = QualityEngine_LocationScore(direction, atr, ev, c.extension_penalty, c.location_known_bad);
   c.relationship_bonus = QualityEngine_RelationshipBonus(ENTRY_NORMAL, direction, c.displacement, 0, c.smc, c.event_id);
   if(ms.valid && ms.direction == direction && ms.strength >= 55)
      c.relationship_bonus += 4;
   c.regime_adj = QualityEngine_RegimePolicy(direction, ENTRY_NORMAL, c.location_quality, c.direction_quality);

   QualityEngine_Finalize(c);
   return c;
  }


CandidateScore QualityEngine_ScoreMomentum(const int direction, const double atr, const MarketEvidence &ev)
  {
   CandidateScore c;
   ZeroMemory(c);
   MomentumState ms = MomentumEngine_Evaluate(atr);
   if(!ms.valid || ms.direction != direction || ms.strength < 55)
     {
      c.valid = false;
      return c;
     }
   // Extreme extension without continuation context → invalid momentum candidate
   if(MathAbs(ms.extension_atr) >= 2.5 && ms.strength < 70)
     {
      c.valid = false;
      return c;
     }
   c.valid = true;
   c.strategy = ENTRY_MOMENTUM;
   c.direction = direction;
   c.event_id = (long)(ms.strength * 100 + direction);

   c.momentum = ms.strength / 5;
   c.displacement = QualityEngine_DispPoints(ev.body_atr);
   c.structure = 8;
   c.liquidity = 0;
   SMCConfluence smc = SMC_Evaluate(direction);
   c.smc = smc.score_bonus;

   QualityEngine_FillDirectionComponents(c, direction, ev, 8, 8, 10, -6);
   c.direction_quality = MathMin(100, 40 + ms.strength / 2 + MathMin(15, c.displacement));
   CandleQuality cq = CandleQuality_Evaluate(atr, direction);
   c.candle_quality = cq.score;
   c.location_quality = QualityEngine_LocationScore(direction, atr, ev, c.extension_penalty, c.location_known_bad);
   c.relationship_bonus = (c.smc >= 6) ? 6 : 2;
   c.regime_adj = QualityEngine_RegimePolicy(direction, ENTRY_NORMAL, c.location_quality, c.direction_quality);
   // Elevated vol helps momentum path
   if(VolRegime_Current() == VOL_ELEVATED || VolRegime_Current() == VOL_HIGH)
      c.regime_adj += 4;

   QualityEngine_Finalize(c);
   return c;
  }

bool QualityEngine_SelectBest(const CandidateScore &a, const CandidateScore &b, const CandidateScore &c,
                              CandidateScore &best)
  {
   best.valid = false;
   best.final_score = -1;
   if(a.valid && a.final_score > best.final_score) best = a;
   if(b.valid && b.final_score > best.final_score) best = b;
   if(c.valid && c.final_score > best.final_score) best = c;
   return best.valid;
  }

bool QualityEngine_SelectBest4(const CandidateScore &a, const CandidateScore &b,
                               const CandidateScore &c, const CandidateScore &d,
                               CandidateScore &best)
  {
   QualityEngine_SelectBest(a, b, c, best);
   if(d.valid && d.final_score > best.final_score) best = d;
   return best.valid;
  }

//--- Opportunity freshness: same thesis ≠ new opportunity; regeneration = new
bool QualityEngine_IsFreshOpportunity(const CandidateScore &cand)
  {
   if(!cand.valid) return false;

   if(g_opp_last_time == 0 || g_opp_last_direction == 0)
      return true;

   if(cand.direction != g_opp_last_direction)
      return true;

   // New BOS/Sweep event id always fresh
   if(cand.event_id != 0 && cand.event_id != g_opp_last_event_id)
      return true;

   // Strategy change with non-bad location
   if(cand.strategy != g_opp_last_strategy && !cand.location_known_bad)
      return true;

   // NORMAL: identity-based (not displacement-required)
   if(cand.strategy == ENTRY_NORMAL)
     {
      // New NORMAL opportunity id means market regenerated the setup
      if(cand.event_id != 0 && cand.event_id != g_opp_last_event_id)
         return true;
      // Same NORMAL opportunity id still active → consumed
      if(cand.event_id != 0 && cand.event_id == g_opp_last_event_id)
         return false;
      // Fallback: same direction NORMAL without new id → consumed
      if(g_opp_last_strategy == ENTRY_NORMAL)
         return false;
     }

   if(cand.strategy == g_opp_last_strategy && cand.event_id == 0)
      return false;

   return true;
  }

// Build deterministic NORMAL opportunity id from regime + direction + structure epoch
long QualityEngine_BuildNormalOppId(const int direction, const MarketEvidence &ev)
  {
   // Change identity when: direction flips, structure state changes, or
   // price has pulled back meaningfully toward origin (regeneration).
   long struct_epoch = (long)g_struct.next_signal_id; // advances with structure activity
   // Pullback regeneration: if we have a prior NORMAL ref price and price retraced ≥0.35 ATR
   bool regenerated = false;
   if(g_normal_opp_dir == direction && g_normal_opp_ref_price > 0 && ev.atr > 0)
     {
      double move = MathAbs(ev.close1 - g_normal_opp_ref_price) / ev.atr;
      // Significant pullback from last entry/ref then continuation can regenerate
      if(direction == SIGNAL_SELL && ev.close1 > g_normal_opp_ref_price + 0.35 * ev.atr)
         regenerated = true; // rally against prior sell thesis → new short opportunity possible
      if(direction == SIGNAL_BUY && ev.close1 < g_normal_opp_ref_price - 0.35 * ev.atr)
         regenerated = true;
     }
   if(g_normal_opp_dir != direction || g_normal_opp_dir == 0 || regenerated)
     {
      g_normal_opp_id++;
      if(g_normal_opp_id <= 0) g_normal_opp_id = 1;
      g_normal_opp_dir = direction;
      g_normal_opp_ref_price = ev.close1;
      g_normal_opp_born = TimeCurrent();
     }
   // Mix direction + id into stable positive long
   long id = g_normal_opp_id * 10 + (direction == SIGNAL_BUY ? 1 : 2);
   return id;
  }

void QualityEngine_MarkOpportunityConsumed(const CandidateScore &cand)
  {
   g_opp_last_direction = cand.direction;
   g_opp_last_strategy  = cand.strategy;
   g_opp_last_event_id  = cand.event_id;
   g_opp_last_time      = TimeCurrent();
   g_opp_last_score     = cand.final_score;
  }

#endif
