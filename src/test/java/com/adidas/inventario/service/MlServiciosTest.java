package com.adidas.inventario.service;

import java.net.ConnectException;

import com.adidas.inventario.dto.ForecastResponseDTO;
import com.adidas.inventario.repository.PrediccionDemandaRepository;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.*;

class MlServiciosTest {
    private MockRestServiceServer servidor(Object servicio) {
        RestTemplate http = (RestTemplate) ReflectionTestUtils.getField(servicio, "restTemplate");
        return MockRestServiceServer.bindTo(http).build();
    }

    @Test
    void distingueListaVaciaDeUnaConexionFallida() {
        RecomendacionService servicio = new RecomendacionService();
        MockRestServiceServer python = servidor(servicio);
        python.expect(requestTo("http://localhost:8000/recomendar/P1"))
            .andRespond(withSuccess("{\"producto_base\":\"P1\",\"recomendaciones\":[]}", MediaType.APPLICATION_JSON));
        assertTrue(servicio.obtenerSimilares("P1").isEmpty());
        python.verify();
        python.reset();
        python.expect(requestTo("http://localhost:8000/recomendar/P1"))
            .andRespond(withException(new ConnectException("Conexión rechazada")));
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
            () -> servicio.obtenerSimilares("P1"));
        assertEquals(503, error.getStatusCode().value());
        python.verify();
    }

    @Test
    void conservaElContratoDeLaRecomendacion() {
        RecomendacionService servicio = new RecomendacionService();
        MockRestServiceServer python = servidor(servicio);
        python.expect(requestTo("http://localhost:8000/recomendar/ADI42"))
            .andRespond(withSuccess("""
                {"producto_base":"ADI42","recomendaciones":[{
                  "id_prod":"ULTRA42","codigo":"ULTRA-42","nombre":"ULTRABOOST 5",
                  "color":"White","precio_venta":160,"stock":9,"imagen_url":null,"similitud":40.3
                }]}
                """, MediaType.APPLICATION_JSON));
        var resultado = servicio.obtenerSimilares("ADI42");
        assertEquals("ULTRA42", resultado.get(0).getIdProd());
        assertEquals(9, resultado.get(0).getStock());
        python.verify();
    }

    @Test
    void informaProductoInexistente() {
        RecomendacionService servicio = new RecomendacionService();
        MockRestServiceServer python = servidor(servicio);
        python.expect(requestTo("http://localhost:8000/recomendar/NOEXISTE"))
            .andRespond(withStatus(HttpStatus.NOT_FOUND));
        assertEquals(404, assertThrows(ResponseStatusException.class,
            () -> servicio.obtenerSimilares("NOEXISTE")).getStatusCode().value());
        python.verify();
    }

    @Test
    void rechazaRespuestaIncompletaDelRecomendador() {
        RecomendacionService servicio = new RecomendacionService();
        MockRestServiceServer python = servidor(servicio);
        python.expect(requestTo("http://localhost:8000/recomendar/P1"))
            .andRespond(withSuccess("{}", MediaType.APPLICATION_JSON));
        assertEquals(502, assertThrows(ResponseStatusException.class,
            () -> servicio.obtenerSimilares("P1")).getStatusCode().value());
        python.verify();
    }

    @Test
    void historialInsuficienteNoGuardaPredicciones() {
        PrediccionDemandaService servicio = new PrediccionDemandaService();
        PrediccionDemandaRepository repositorio = mock(PrediccionDemandaRepository.class);
        ReflectionTestUtils.setField(servicio, "prediccionRepository", repositorio);
        MockRestServiceServer python = servidor(servicio);
        python.expect(requestTo("http://localhost:8000/predecir?horizonte=MENSUAL"))
            .andRespond(withStatus(HttpStatus.valueOf(422)));
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
            () -> servicio.ejecutarYGuardarPrediccion("MENSUAL"));
        assertEquals(422, error.getStatusCode().value());
        assertTrue(error.getReason().contains("Historial insuficiente"));
        verifyNoInteractions(repositorio);
        python.verify();
    }

    @Test
    void prediccionSinConexionInforma503() {
        PrediccionDemandaService servicio = new PrediccionDemandaService();
        MockRestServiceServer python = servidor(servicio);
        python.expect(requestTo("http://localhost:8000/predecir?horizonte=SEMANAL"))
            .andRespond(withException(new ConnectException("Conexión rechazada")));
        assertEquals(503, assertThrows(ResponseStatusException.class,
            () -> servicio.ejecutarYGuardarPrediccion("SEMANAL")).getStatusCode().value());
        python.verify();
    }

    @Test
    void validaHorizonteAntesDeConsultarPython() {
        PrediccionDemandaService servicio = new PrediccionDemandaService();
        MockRestServiceServer python = servidor(servicio);
        assertEquals(400, assertThrows(ResponseStatusException.class,
            () -> servicio.ejecutarYGuardarPrediccion("OTRO")).getStatusCode().value());
        python.verify();
    }

    @Test
    void guardaLaPrediccionDeCadaTallaDelResultadoReal() {
        PrediccionDemandaService servicio = new PrediccionDemandaService();
        PrediccionDemandaRepository repositorio = mock(PrediccionDemandaRepository.class);
        ReflectionTestUtils.setField(servicio, "prediccionRepository", repositorio);
        MockRestServiceServer python = servidor(servicio);
        python.expect(requestTo("http://localhost:8000/predecir?horizonte=SEMANAL"))
            .andRespond(withSuccess("""
                {"algoritmo":"RandomForestRegressor","horizonte":"SEMANAL",
                 "periodo_objetivo":"Semana del 07/12/2026",
                 "metricas_evaluacion":{"semanas_entrenamiento":20,"semanas_prueba":4,"mae_pares":2.5,"rmse_pares":3.1},
                 "predicciones":[{"id_prod":"P1","codigo":"ADI-40","nombre":"ADIZERO","talla":"40",
                   "stock_actual":3,"cantidad_estimada":7,"deficit_estimado":4}]}
                """, MediaType.APPLICATION_JSON));
        ForecastResponseDTO resultado = servicio.ejecutarYGuardarPrediccion("semanal");
        assertEquals("P1", resultado.getPredicciones().get(0).getIdProd());
        verify(repositorio).save(argThat(p -> p.getIdProd().equals("P1")
            && p.getCantidadEstimada() == 7 && p.getDeficitEstimado() == 4));
        python.verify();
    }
}
