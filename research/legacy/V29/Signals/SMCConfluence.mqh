//+------------------------------------------------------------------+
//| SMCConfluence.mqh - aggregate OB/FVG/SD/Breakout + session context |
//| Never generates orders.                                            |
//+------------------------------------------------------------------+
#ifndef V20_SMC_CONFLUENCE_MQH
#define V20_SMC_CONFLUENCE_MQH

#include "FVGEngine.mqh"
#include "OrderBlockEngine.mqh"
#include "SupplyDemandEngine.mqh"
#include "BreakoutEngine.mqh"
#include "../Market/SessionLiquidity.mqh"
#include "../Market/LiquidityLevels.mqh"
#include "../Market/VolRegime.mqh"
#include "../Core/V20SMCTypes.mqh"

void SMC_UpdateAll(const double atr)
  {
   FVGEngine_UpdateOnNewBar(atr);
   OrderBlockEngine_UpdateOnNewBar(atr);
   SupplyDemandEngine_UpdateOnNewBar(atr);
   BreakoutEngine_UpdateOnNewBar(atr);
   SessionLiquidity_Update();
   VolRegime_UpdateOnNewBar();
  }

void SMC_InitAll()
  {
   FVGEngine_Init();
   OrderBlockEngine_Init();
   SupplyDemandEngine_Init();
   BreakoutEngine_Init();
   SessionLiquidity_Init();
   LiquidityLevels_Init();
   VolRegime_Init();
  }

SMCConfluence SMC_Evaluate(const int direction)
  {
   SMCConfluence c;
   c.has_fvg = false; c.has_ob = false; c.has_sd = false;
   c.has_bos_same_dir = false; c.has_sweep_same_dir = false;
   c.has_session_liq = false;
   c.score_bonus = 0;
   c.detail = "";

   FVGZone fvg;
   if(FVGEngine_HasActive(direction, fvg))
     {
      c.has_fvg = true;
      c.score_bonus += 6;
      c.detail += "FVG ";
     }
   OrderBlockZone ob;
   if(OrderBlockEngine_HasActive(direction, ob))
     {
      c.has_ob = true;
      c.score_bonus += 8;
      c.detail += "OB ";
     }
   SupplyDemandZone sd;
   if(SupplyDemandEngine_HasActive(direction, sd))
     {
      c.has_sd = true;
      c.score_bonus += 7;
      c.detail += "SD ";
     }
   if(BreakoutEngine_HasActive(direction))
     {
      c.score_bonus += 4;
      c.detail += "BRK ";
     }
   double sess_lvl = 0, sess_dist = 0; string sess_tag = "";
   if(SessionLiquidity_NearestLevel(sess_lvl, sess_dist, sess_tag))
     {
      double atr = MarketData_GetATR(0);
      if(atr > 0 && sess_dist <= atr * 1.0)
        {
         c.has_session_liq = true;
         c.score_bonus += 3;
         c.detail += "SESS:" + sess_tag + " ";
        }
     }
   if(c.score_bonus > 25) c.score_bonus = 25;
   if(c.detail == "") c.detail = "NONE";
   return c;
  }

bool SMC_GetStructuralSL(const int direction, double &anchor)
  {
   if(OrderBlockEngine_GetSLAnchor(direction, anchor)) return true;
   if(SupplyDemandEngine_GetSLAnchor(direction, anchor)) return true;
   return false;
  }

#endif
